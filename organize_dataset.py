import os
import shutil

VIDS_DIR = "vids"
REAL_DIR = os.path.join(VIDS_DIR, "Real")
FAKE_DIR = os.path.join(VIDS_DIR, "Fake")

def organize():
    if not os.path.exists(VIDS_DIR):
        print(f"Directory {VIDS_DIR} does not exist.")
        return

    os.makedirs(REAL_DIR, exist_ok=True)
    os.makedirs(FAKE_DIR, exist_ok=True)

    files = [f for f in os.listdir(VIDS_DIR) if os.path.isfile(os.path.join(VIDS_DIR, f))]
    
    print(f"Found {len(files)} files in {VIDS_DIR}...")
    
    for f in files:
        src = os.path.join(VIDS_DIR, f)
        lower_name = f.lower()
        
        # Heuristic: if 'deepfake' or 'fake' in name -> Fake, else Real
        if "deepfake" in lower_name or "fake" in lower_name:
            dst = os.path.join(FAKE_DIR, f)
            print(f"Moving {f} -> Fake")
        else:
            dst = os.path.join(REAL_DIR, f)
            print(f"Moving {f} -> Real")
            
        try:
            shutil.move(src, dst)
        except Exception as e:
            print(f"Error moving {f}: {e}")

    print("Organization Complete.")

if __name__ == "__main__":
    organize()
