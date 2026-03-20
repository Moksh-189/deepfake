import torch
import sys
import os

# Ensure backend folder is in path
sys.path.append(os.path.join(os.getcwd(), 'backend'))

try:
    from backend.forensic_v2_model import ForensicSwinV2
    from backend.temporal_components import MultiStageTCN
    from backend.bio_components import OpticalFlowBlock
except ImportError:
    # Try direct import if running from root
    from forensic_v2_model import ForensicSwinV2
    from temporal_components import MultiStageTCN
    from bio_components import OpticalFlowBlock

def verify():
    print("Verifying Architecture 2.0...")
    
    # 1. Initialize Model
    try:
        # Pretrained=False to avoid downloading weights
        model = ForensicSwinV2(num_classes=2, pretrained=False) 
        print("Model initialized successfully.")
    except Exception as e:
        print(f"Model initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return

    # 2. Check Micro Backbone
    micro_name = model.backbone_micro.__class__.__name__
    print(f"Micro Backbone Class: {micro_name}")
    # MobileNetV3 usually has 'MobileNetV3' in name
    
    # 3. Check Temporal Block
    if hasattr(model.temporal, 'mstcn'):
        print("MSTCN present in ForensicTemporalBlock.")
    else:
        print("ERROR: MSTCN not found in ForensicTemporalBlock.")

    # 4. Check OpticalFlowBlock
    # Check conv input channels
    first_conv = model.optflow.conv[0]
    print(f"OpticalFlowBlock Input Channels: {first_conv.in_channels} (Expected 2)")

    # 5. Forward Pass
    B, T = 1, 2
    inputs = {
        'global': torch.randn(B, T, 3, 512, 512),
        'face':   torch.randn(B, T, 3, 512, 512),
        'eyes':   torch.randn(B, T, 3, 512, 512),
        'mouth':  torch.randn(B, T, 3, 512, 512),
        'flow':   torch.randn(B, T, 2, 512, 512)
    }
    
    print("Running Forward Pass...", flush=True)
    try:
        logits = model(inputs)
        print("Forward Pass Successful.")
        print(f"Output Shape: {logits.shape}")
    except Exception as e:
        print(f"Forward Pass Failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    verify()
