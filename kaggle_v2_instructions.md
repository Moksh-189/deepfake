# Kaggle Training Instructions (Two-Phase Workflow)

This guide implements the optimized **Two-Phase** approach for training on large datasets like FaceForensics++ without hitting Kaggle's 12-hour timeout.

---

## Overview

| Phase | Notebook | Purpose | Output |
|-------|----------|---------|--------|
| **1** | `kaggle_preprocessing.ipynb` | Extract features, save `.npz` | New Kaggle Dataset |
| **2** | `kaggle_setup.ipynb` | Train model on `.npz` files | `forensic_swinv2.pt` |

---

## Prerequisites

1.  **Kaggle Account** with phone verification (for GPU access).
2.  **Upload Code:** Upload `backend_code.zip` as a Kaggle Dataset named `forensic-backend-code`.
3.  **Choose Data:** Add `sorokin/faceforensics` (or your preferred dataset).

---

## Phase 1: Preprocessing (Run ONCE)

This step extracts Face, Eyes, Mouth crops and Optical Flow, saving them as `.npz` files.

1.  **Create Notebook:** New Kaggle Notebook.
2.  **Add Inputs:**
    *   `forensic-backend-code` (your uploaded code)
    *   `sorokin/faceforensics` (or your raw data)
3.  **Enable GPU:** Session Options -> Accelerator -> GPU P100.
4.  **Paste & Run:**

```python
# Phase 1: Preprocessing
import os
import shutil
import glob

os.system('pip install mediapipe tqdm -q')

# ROBUST: Find and copy backend code
if not os.path.exists("backend"):
    # Search for preprocess.py recursively
    found = glob.glob("/kaggle/input/**/preprocess.py", recursive=True)
    if found:
        src_dir = os.path.dirname(found[0])
        shutil.copytree(src_dir, "backend", dirs_exist_ok=True)
        print(f"Backend code copied from: {src_dir}")
    else:
        print("ERROR: preprocess.py not found! Check 'forensic-backend-code' dataset.")
        print("Contents of /kaggle/input:")
        for root, dirs, files in os.walk("/kaggle/input"):
            for f in files:
                print(os.path.join(root, f))
        raise FileNotFoundError("Backend code missing!")

# ROBUST: Find FaceForensics++ dataset
# Look for folders like 'Deepfakes', 'original', 'Face2Face' etc.
input_dir = None
for root, dirs, files in os.walk("/kaggle/input"):
    dir_names = [d.lower() for d in dirs]
    if any(x in dir_names for x in ['deepfakes', 'original', 'face2face', 'faceswap', 'real', 'fake']):
        input_dir = root
        print(f"Found dataset at: {input_dir}")
        break

if input_dir is None:
    print("ERROR: No compatible dataset found!")
    raise FileNotFoundError("Add FaceForensics++ or similar dataset.")

# Run preprocessing (limit to 20k files, skip slow MediaPipe)
cmd = f"python backend/preprocess.py --input_dir '{input_dir}' --output_dir '/kaggle/working/Preprocessed_Dataset' --max_files 20000 --skip_mediapipe"
print(f"Running: {cmd}")
os.system(cmd)
```

5.  **Save as Dataset:**
    *   File -> Save Version -> Save & Run All.
    *   After it completes, go to **Output** tab.
    *   Click **"New Dataset"** -> Name it `forensic-preprocessed-npz`.

---

## Phase 2: Training (Main Training Loop)

1.  **Create NEW Notebook.**
2.  **Add Inputs:**
    *   `forensic-backend-code`
    *   `forensic-preprocessed-npz` (from Phase 1)
3.  **Enable GPU:** P100.
4.  **Paste & Run:**

```python
# Phase 2: Training on Preprocessed Data
import os
import shutil
import glob

os.system('pip install timm einops tqdm -q')

# Setup code
if not os.path.exists("backend"):
    for root, dirs, files in os.walk("/kaggle/input"):
        if "train_forensic.py" in files:
            shutil.copytree(root, "backend", dirs_exist_ok=True)
            break

# Find preprocessed dataset
data_dir = None
for root, dirs, files in os.walk("/kaggle/input"):
    if any(f.endswith('.npz') for f in files):
        # Check if parent has Real/Fake structure
        if os.path.exists(os.path.join(root, "..", "Real")) or "Real" in root or "Fake" in root:
            data_dir = os.path.dirname(root) if ("Real" in root or "Fake" in root) else root
            break

if data_dir is None:
    raise FileNotFoundError("No .npz dataset found!")

print(f"Using data: {data_dir}")
real = len(glob.glob(f"{data_dir}/Real/*.npz"))
fake = len(glob.glob(f"{data_dir}/Fake/*.npz"))
print(f"Real: {real}, Fake: {fake}")

# Train with Smart Epochs (16k samples per epoch)
cmd = f"python backend/train_forensic.py --data_dir '{data_dir}' --use_preprocessed --batch_size 32 --epochs 50 --max_samples 16000"
os.system(cmd)
```

5.  **Download Model:** After training, find `forensic_swinv2.pt` in the Output tab.

---

## Expected Results

*   **Phase 1:** ~2-4 hours depending on dataset size.
*   **Phase 2:** ~1 hour per epoch (16k samples). Total ~3-5 hours for 50 epochs.
*   **Model:** `forensic_swinv2.pt` ready for inference.

---

## Troubleshooting

| Error | Solution |
|-------|----------|
| `No .npz files found` | Phase 1 didn't complete. Check preprocessing logs. |
| `CUDA OOM` | Reduce batch_size to 16. |
| `Timeout` | Reduce max_samples or epochs. Save checkpoints. |
