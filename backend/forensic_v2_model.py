import torch
import torch.nn as nn
import timm
import torch
import torch.nn as nn
import timm
from temporal_components import ForensicTemporalBlock
from bio_components import PhysNet, OpticalFlowBlock


class SEBlock(nn.Module):
    """
    Squeeze-and-Excitation Block to re-weight feature channels.
    Used to balance Visual (Strong) vs Bio/Motion (Weak) features.
    """
    def __init__(self, channel, reduction=16):
        super(SEBlock, self).__init__()
        self.avg_pool = nn.AdaptiveAvgPool1d(1)
        self.fc = nn.Sequential(
            nn.Linear(channel, channel // reduction, bias=False),
            nn.ReLU(inplace=True),
            nn.Linear(channel // reduction, channel, bias=False),
            nn.Sigmoid()
        )

    def forward(self, x):
        # x: (B, T, C)
        b, t, c = x.shape
        # Permute to (B, C, T) for pooling
        y = x.permute(0, 2, 1)
        y = self.avg_pool(y).view(b, c)
        y = self.fc(y).view(b, 1, c) # (B, 1, C) broadcasting over T
        return x * y

class ForensicSwinV2(nn.Module):
    def __init__(self, num_classes=2, pretrained=True):
        super(ForensicSwinV2, self).__init__()
        
        # 1. Backbones
        
        # Backbone 1: Macro (Global + Face) - Keep SwinV2 Tiny
        # Override img_size to 512 to support user requirement.
        self.backbone_macro = timm.create_model('swinv2_tiny_window8_256.ms_in1k', pretrained=pretrained, num_classes=0, img_size=256)
        
        # Backbone 2: Micro (Eyes + Mouth) - Switch to MobileNetV3-Small for VRAM efficiency
        # mobilenetv3_small_100 output features ~576
        self.backbone_micro = timm.create_model('mobilenetv3_small_100', pretrained=pretrained, num_classes=0)
        
        # Determine dimensions dynamically via dummy forward
        with torch.no_grad():
            dummy = torch.randn(1, 3, 256, 256)
            dim_macro = self.backbone_macro(dummy).shape[1]
            dim_micro = self.backbone_micro(dummy).shape[1]
        
        # Fusion Layer (Spatial, per frame)
        # Concatenate 4 vectors: Global, Face (Macro) + Eyes, Mouth (Micro)
        total_dim = (dim_macro * 2) + (dim_micro * 2)
        
        self.spatial_fusion = nn.Sequential(
            nn.Linear(total_dim, 512),
            nn.GELU(),
            nn.Dropout(0.3)
        )
        
        # Bio Components
        self.physnet = PhysNet() # Output 64 dim
        self.optflow = OpticalFlowBlock() # Output 32 dim
        
        # Feature Balancing (Spatial 512 + Phys 64 + Flow 32 = 608)
        self.se_block = SEBlock(channel=608)
        
        # Temporal Block (MSTCN)
        self.temporal = ForensicTemporalBlock(input_dim=608)

    def forward_features(self, x, backbone):
        # x is (Batch*Frames, C, H, W)
        # Swin expects fixed size usually, but handles dynamic within limits.
        # We assume input is resized to 256x256 (model native) or similar.
        feat = backbone(x)
        return feat

    def forward(self, inputs):
        """
        inputs: dict
          - 'global': (B, T, 3, H, W)
          - 'face':   (B, T, 3, H, W) 
          - 'eyes':   (B, T, 3, H, W)
          - 'mouth':  (B, T, 3, H, W)
          - 'flow':   (B, T, C, H, W) [Optional/Required]
        """
        # Collapse Batch and Time for spatial processing
        b, t, c, h, w = inputs['global'].shape
        
        # Process Macro
        global_in = inputs['global'].view(b*t, c, h, w)
        face_in   = inputs['face'].view(b*t, c, h, w)
        
        feat_global = self.forward_features(global_in, self.backbone_macro)
        feat_face   = self.forward_features(face_in, self.backbone_macro)
        
        # Process Micro
        # Eyes/Mouth might be smaller resolution? 
        # If we resize all to 256x256 before batching, it helps.
        eyes_in   = inputs['eyes'].view(b*t, c, h, w)
        mouth_in  = inputs['mouth'].view(b*t, c, h, w)
        
        feat_eyes  = self.forward_features(eyes_in, self.backbone_micro)
        feat_mouth = self.forward_features(mouth_in, self.backbone_micro)
        
        # Concatenate
        combined = torch.cat([feat_global, feat_face, feat_eyes, feat_mouth], dim=1)
        
        # Spatial Fusion (B*T, 512)
        spatial_feat = self.spatial_fusion(combined)
        
        # Reshape for Temporal (B, T, 512)
        spatial_feat = spatial_feat.view(b, t, -1)
        
        # Bio Features (PhysNet on Face)
        phys_feat = self.physnet(inputs['face']) # (B, T, 64)
        
        # Optical Flow (Pre-calculated Input)
        # Check if flow key exists, else zero? For now assume it exists as per req.
        if 'flow' in inputs:
            flow_feat = self.optflow(inputs['flow']) # (B, T, 32)
        else:
             # Fallback if no flow provided (e.g. init test)
            device = inputs['global'].device
            flow_feat = torch.zeros(b, t, 32, device=device)

        # Concatenate All (Spatial + Bio)
        # (B, T, 512+64+32)
        full_feat = torch.cat([spatial_feat, phys_feat, flow_feat], dim=2)
        
        # Apply SE Block to balance features
        full_feat = self.se_block(full_feat)
        
        # Temporal Processing (Mamba + MSTCN)
        logits = self.temporal(full_feat)
        
        if not getattr(self, 'printed', False):
            print(f"\n[DEBUG] Tensor Shapes:")
            print(f"  Inputs Global: {inputs['global'].shape}")
            print(f"  Inputs Face:   {inputs['face'].shape}")
            print(f"  Inputs Flow:   {inputs['flow'].shape if 'flow' in inputs else 'None'}")
            print(f"  Spatial Feat:  {spatial_feat.shape}")
            print(f"  Phys Feat:     {phys_feat.shape}")
            print(f"  Flow Feat:     {flow_feat.shape}")
            print(f"  Combined:      {full_feat.shape}")
            print(f"  Logits:        {logits.shape}\n")
            self.printed = True
        
        return logits
