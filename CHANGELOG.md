# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.0.0] - 2026-02-05
### Added
- Kaggle P100 cloud environment support for high-performance training.
- Two-Phase Data Pipeline: decoupled data processing from model training.
- Pre-computed `.npz` tensor storage format for intermediate storage (contains face, eyes, mouth, flow tensors).
- "Smart Epoch" Sampling Strategy: using `torch.utils.data.RandomSampler` to sample 16,000 random items per epoch.
- Detection of facial features using a new bandpass filtering technique (zero-phase filtfilt) in the bio-liveness detector to accurately isolate cardiac frequencies.
- `--skip_mediapipe` flag for fast geometric center-cropping.
- Pure PyTorch `OptimizedForensicDataset` to replace DALI dependencies.
- Recursive `glob.glob()` search for internal resources to handle Kaggle's dynamic directory structures.
- `preprocess.py` standalone CLI tool for Phase 1 data processing.
- `kaggle_v2_instructions.md` user guide.

### Changed
- Changed basic architecture to fix fatal logic errors using a new dual-backbone design (Macro SwinV2 + Micro MobileNetV3) and a Squeeze-and-Excitation (SE) Block for optimal feature balancing.
- Scaled training batch size to 32+ (from 1-2).
- Reduced CPU load during training to < 5% (from 100%).
- Swapped FaceForensics++ Video dataset to FaceForensics++ C23 Image dataset for faster preprocessing.
- Updated `train_forensic.py` with `--use_preprocessed` flag.
- Precise `pip install` commands isolating `media-pipe`, `timm`, and `einops` to prevent dependency conflicts.

### Removed
- NVIDIA DALI dependency due to Kaggle environment incompabilities.
- On-the-fly data processing using `cv2.read()` and MediaPipe during training.

## [1.0.0] - Initial Hackathon Release
### Added
- TrustSentinel initial release as a comprehensive security solution.
- React + Vite Frontend with Cyberpunk aesthetic, real-time scanning, animated shields, and rPPG visualization.
- FastAPI Backend API for threat detection.
- Phishing Shield: High-speed URL threat detection using Redis Bloom Filters and URLHaus dataset (O(1) lookups).
- Bio-Liveness Detector (Deepfake Shield): rPPG-based liveness detection using MediaPipe Face Mesh and Heart Rate (BPM) FFT analysis.
- Standalone Deepfake Detector tool (`deepfake_tool/sentinel_vision.py`).
- Docker-based setup for Redis Bloom Filter support.
