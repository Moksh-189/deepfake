# Check if WSL is installed
wsl --status
if ($LASTEXITCODE -ne 0) {
    Write-Host "WSL is not installed or not running. Please install WSL2 first."
    exit
}

Write-Host "Installing DALI in WSL2..."

# 1. Update pip in WSL
wsl -u root -- python3 -m pip install --upgrade pip

# 2. Install NVIDIA DALI (CUDA 12.0)
# Assuming the user has CUDA drivers on Windows (which flow through to WSL2)
wsl -u root -- pip install nvidia-dali-cuda120

# 3. Verify Installation
Write-Host "Verifying DALI installation..."
wsl -- python3 -c "import nvidia.dali; print('DALI Version:', nvidia.dali.__version__)"

if ($?) {
    Write-Host "DALI installed successfully in WSL2!"
}
else {
    Write-Host "DALI installation failed."
}
