# Migrating Training to Kaggle (P100 GPU)

Since your local RTX 4050 (6GB) is hitting memory limits with the 512x512 architecture, moving to Kaggle (Tesla P100, 16GB VRAM) is the perfect solution.

## Step 1: Prepare Your Data & Code

1.  **Code**:
    *   Go to your project folder `e:\CyberSecurity_Project`.
    *   Right-click the `backend` folder -> **Send to** -> **Compressed (zipped) folder**.
    *   Name it `backend_code.zip`.

2.  **Dataset**:
    *   **Option A: Your Custom Data**:
        *   Navigate to your **FULL** dataset location (e.g., `C:\Users\Moksh Reddy\Desktop\CyberSecurity & Digital Trust\vids`).
        *   Right-click the folder -> **Send to** -> **Compressed (zipped) folder**.
        *   Name it `forensic_data.zip`.
    *   **Option B: Standard Dataset (140k)**:
        *   If you are using the public "140k Real and Fake Faces" dataset, you do **NOT** need to upload it.
        *   Skip the upload step for data. You will add it directly in the Notebook.

## Step 2: Upload to Kaggle

1.  Log in to [Kaggle](https://www.kaggle.com/).
2.  Go to **Datasets** -> **+ New Dataset**.
3.  **Upload `backend_code.zip`**:
    *   Drag and drop `backend_code.zip`.
    *   Name the dataset: `forensic-backend-code`.
    *   Create.
4.  **Upload `forensic_data.zip`** (Only if using Option A):
    *   Create another new dataset.
    *   Drag and drop `forensic_data.zip`.
    *   Name the dataset: `forensic-video-data`.
    *   Create.

## Step 3: Create Training Notebook

1.  Go to **Code** -> **+ New Notebook**.
2.  **Add Data**:
    *   Click **+ Add Input** (right sidebar).
    *   **For Code**: Search for "forensic-backend-code" (your dataset) -> Add.
    *   **For Data (Option A)**: Search for "forensic-video-data" (your uploaded dataset) -> Add.
    *   **For Data (Option B)**: Search for "**140k-real-and-fake-faces**" (public dataset) -> Add.
3.  **Configure GPU**:
    *   Open "Session Options" (three dots or sidebar).
    *   **Accelerator**: Select **GPU P100**.
    *   **Internet**: **On** (required to install `timm`, `mediapipe`).

## Step 4: Run Training

Copy and paste the following code into a generic code cell in your notebook:

```python
# 1. Install Dependencies
!pip install timm einops mediapipe -q

# 2. Setup Workspace
import os
import shutil

if not os.path.exists("backend"):
    print("Setting up backend code...")
    
    # Recursive search for train_forensic.py in /kaggle/input
    code_src = None
    for root, dirs, files in os.walk("/kaggle/input"):
        if "train_forensic.py" in files:
            code_src = root
            break
            
    if code_src:
        print(f"Found source code at: {code_src}")
        # Copy contents to backend/
        # dirs_exist_ok=True allows overwriting if backend/ exists
        shutil.copytree(code_src, "backend", dirs_exist_ok=True)
        print("Backend setup complete.")
    else:
        print("CRITICAL ERROR: Could not find train_forensic.py in /kaggle/input")
        print("Listing all input files for debugging:")
        for root, dirs, files in os.walk("/kaggle/input"):
            for f in files:
                print(os.path.join(root, f))

# 3. Run Training
# P100 can handle larger batches/sequences than RTX 4050
import os

if not os.path.exists("backend/train_forensic.py"):
    raise FileNotFoundError("backend/train_forensic.py not found! Did step 2 complete successfully?")

MAX_SAMPLES = 8000 # Limit to 8000 videos to Ensure <3 hour training

data_dir = "/kaggle/input/forensic-video-data/vids"
if not os.path.exists(data_dir):
    data_dir = "/kaggle/input/forensic-video-data"

# Check for Celeb-DF v2
celeb_df_path = "/kaggle/input/celeb-df-v2"
if os.path.exists(celeb_df_path):
    print(f"Found Celeb-DF v2 at: {celeb_df_path}")
    data_dir = celeb_df_path
elif not os.path.exists(data_dir):
    # Standard 140k dataset path
    possible_140k = "/kaggle/input/140k-real-and-fake-faces/real_vs_fake/real-vs-fake"
    if os.path.exists(possible_140k):
        data_dir = possible_140k
        print(f"Using 140k dataset at: {data_dir}")

print(f"Starting training with Data Dir: {data_dir}, Max Samples: {MAX_SAMPLES}")

!python backend/train_forensic.py \
    --data_dir "$data_dir" \
    --batch_size 16 \
    --sequence_length 32 \
    --epochs 50 \
    --max_samples $MAX_SAMPLES
```

## Step 5: Download Model

Once training finishes:
1.  Look at the **Output** section (right sidebar) or `/kaggle/working`.
2.  Find `forensic_swinv2.pt`.
3.  Click the three dots -> **Download**.
4.  Place this file back into your local `e:\CyberSecurity_Project\backend\` folder.

You can then run inference locally!
