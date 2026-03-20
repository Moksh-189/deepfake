import torch
import os
import sys

print("=== Prerequisite Check ===")

# 1. GPU & AMP
if torch.cuda.is_available():
    print(f"[OK] GPU Available: {torch.cuda.get_device_name(0)}")
    print(f"[OK] CUDA Version: {torch.version.cuda}")
else:
    print("[FAIL] GPU Not Available. Training will be slow.")

# 2. DALI
try:
    import nvidia.dali
    print(f"[OK] DALI Available: {nvidia.dali.__version__}")
    dali_available = True
except ImportError:
    print("[FAIL] DALI Not Found. `import nvidia.dali` failed.")
    dali_available = False

# 3. Dataset
data_path = "vids"
if os.path.exists(data_path):
    print(f"[OK] 'vids' folder exists.")
    real_vids = len(os.listdir(os.path.join(data_path, "Real"))) if os.path.exists(os.path.join(data_path, "Real")) else 0
    fake_vids = len(os.listdir(os.path.join(data_path, "Fake"))) if os.path.exists(os.path.join(data_path, "Fake")) else 0
    print(f"  - Real Videos: {real_vids}")
    print(f"  - Fake Videos: {fake_vids}")
    
    if real_vids + fake_vids < 10:
        print("[WARNING] Very small dataset. Training might overfit or fail.")
else:
    print("[FAIL] 'vids' folder NOT found.")

# 4. Model Arch (Implicit Check)
try:
    from backend.forensic_v2_model import ForensicSwinV2
    print("[OK] ForensicSwinV2 Model Importable.")
except ImportError as e:
    print(f"[FAIL] Model Import Failed: {e}")
except Exception as e:
    print(f"[FAIL] Model Import Error: {e}")
