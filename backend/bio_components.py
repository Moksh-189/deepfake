import torch
import torch.nn as nn
import torch.nn.functional as F

class PhysNet(nn.Module):
    """
    PhysNet: A 3D CNN for Remote Photoplethysmography (rPPG).
    Extracts blood volume pulse signals from facial video.
    
    Simplified implementation based on: 'Remote Heart Rate Measurement From Face Videos Under Realistic Situations'
    """
    def __init__(self, input_channels=3):
        super(PhysNet, self).__init__()
        
        # Encoder (3D Conv)
        self.encoder = nn.Sequential(
            nn.Conv3d(input_channels, 32, kernel_size=(3, 3, 3), padding=(1, 1, 1)),
            nn.BatchNorm3d(32),
            nn.ELU(),
            nn.MaxPool3d((1, 2, 2), stride=(1, 2, 2)),
            
            nn.Conv3d(32, 64, kernel_size=(3, 3, 3), padding=(1, 1, 1)),
            nn.BatchNorm3d(64),
            nn.ELU(),
            nn.MaxPool3d((1, 2, 2), stride=(1, 2, 2)),
            
            nn.Conv3d(64, 64, kernel_size=(3, 3, 3), padding=(1, 1, 1)),
            nn.BatchNorm3d(64),
            nn.ELU(),
            nn.MaxPool3d((1, 2, 2), stride=(1, 2, 2))
        )
        
        # Decoder (to reconstruct signal, but we just want features for classification)
        # We flatten the spatial dims and keep temporal
        
        self.gap = nn.AdaptiveAvgPool3d((None, 1, 1)) # (B, C, T, 1, 1)
        self.head = nn.Sequential(
            nn.Linear(64, 1), # Output 1D signal (Pulse)
        )

    def forward(self, x):
        # x: (B, C, T, H, W) -> PhysNet expects (B, C, T, H, W)
        x = x.permute(0, 2, 1, 3, 4) # (B, C, T, H, W)
        
        features = self.encoder(x)
        pooled = self.gap(features).squeeze(-1).squeeze(-1) # (B, C, T)
        
        # Signal shape: (B, C, T) -> (B, T, C)
        pooled = pooled.permute(0, 2, 1) 
        
        # To get rPPG signal directly roughly
        # rppg = self.head(pooled) 
        
        return pooled # Return features for fusion


class OpticalFlowBlock(nn.Module):
    """
    Computes motion features using simple frame differencing and small CNN.
    Approximates optical flow guidance.
    """
    def __init__(self):
        super(OpticalFlowBlock, self).__init__()
        
        self.conv = nn.Sequential(
            nn.Conv2d(2, 16, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.Conv2d(16, 32, kernel_size=3, padding=1, stride=2),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d((1, 1))
        )
        
    def forward(self, x):
        # x: (B, T, C, H, W) - Input is now pre-calculated flow
        # C should be 2 (dx, dy) or 3 (if visualized/RGB flow).
        
        # Collapse B, T
        b, t, c, h, w = x.shape
        x_flat = x.view(b * t, c, h, w)
        
        # Project Flow to Features
        feat = self.conv(x_flat) # (B*T, 32, 1, 1)
        
        # Reshape to (B, T, 32)
        feat = feat.view(b, t, 32)
        
        return feat

