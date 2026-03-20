import sys
print(f"Python: {sys.executable}")
try:
    import nvidia.dali
    print(f"DALI Version: {nvidia.dali.__version__}")
except ImportError as e:
    print(f"DALI Import Failed: {e}")

try:
    from dali_loader import ForensicDaliLoader
    print("Loader Import Success")
except Exception as e:
    print(f"Loader Import Failed: {e}")
