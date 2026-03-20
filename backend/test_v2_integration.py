import torch
import sys
import os

# Add backend to path
sys.path.append(os.path.join(os.getcwd(), 'backend'))

from forensic_v2_model import ForensicSwinV2

def test_model():
    print("Initializing ForensicSwinV2...")
    try:
        model = ForensicSwinV2(num_classes=2, pretrained=False) # No need to download weights for test
        print("Model initialized.")
    except Exception as e:
        print(f"Failed to init model: {e}")
        return

    # Create dummy inputs
    # Batch=2, Time=10
    B, T = 2, 10
    H, W = 256, 256
    
    inputs = {
        'global': torch.randn(B, T, 3, H, W),
        'face':   torch.randn(B, T, 3, H, W),
        'eyes':   torch.randn(B, T, 3, H, W),
        'mouth':  torch.randn(B, T, 3, H, W)
    }
    
    print("Running forward pass...")
    try:
        logits = model(inputs)
        print(f"Forward pass successful. Output shape: {logits.shape}")
    except Exception as e:
        print(f"Forward pass failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_model()
