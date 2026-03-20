import sys
import os
print(f"CWD: {os.getcwd()}")
print(f"Path: {sys.path}")

try:
    import nvidia.dali
    print("DALI: OK")
except ImportError as e:
    print(f"DALI: FAIL - {e}")

try:
    from dali_loader import ForensicDaliLoader
    print("Loader: OK")
except ImportError as e:
    print(f"Loader: FAIL - {e}")
