# Helper script to setup and run in WSL
Write-Host "Setting up WSL Environment..."

# 1. Install Dependencies (Torch, Timm, OpenCV, etc)
# Using pip inside WSL. 
# We assume 'python3' and 'pip' are available (verified in previous step)

Write-Host "Installing PyTorch & Requirements in WSL..."
wsl -- pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
wsl -- pip install -r requirements.txt
wsl -- pip install opencv-python-headless # Headless for server/WSL
wsl -- pip install timm mediapipe

# 2. Run Training
Write-Host "Starting Training in WSL..."
wsl -- python3 backend/train_forensic.py
