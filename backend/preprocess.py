"""
Preprocessing Script for FaceForensics++ / Video Datasets
==========================================================
This script processes raw videos/images and saves pre-computed tensors
as .npz files for ultra-fast training.

Output Structure:
    Preprocessed_Dataset/
        Real/
            video_001_frame_00.npz  (contains: face, eyes, mouth, flow)
            video_001_frame_05.npz
        Fake/
            video_999_frame_00.npz

Usage:
    python preprocess.py --input_dir /path/to/raw_data --output_dir /path/to/output
"""

import os
import cv2
import numpy as np
import argparse
import glob
from tqdm import tqdm

# MediaPipe Setup
try:
    import mediapipe as mp
    mp_face_mesh = mp.solutions.face_mesh
    MP_AVAILABLE = True
except:
    MP_AVAILABLE = False
    print("WARNING: MediaPipe not available. Using fallback crops.")

# --- Configuration ---
FRAMES_PER_VIDEO = 16  # Extract 16 frames per video
TARGET_SIZE = 256
IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.bmp')
VIDEO_EXTENSIONS = ('.mp4', '.avi', '.mov', '.mkv')


def get_bbox_from_landmarks(landmarks, indices, H, W, pad=0.2):
    """Get bounding box from MediaPipe landmarks."""
    xs = [landmarks[i].x for i in indices]
    ys = [landmarks[i].y for i in indices]
    x1, x2 = min(xs), max(xs)
    y1, y2 = min(ys), max(ys)
    
    w_box = x2 - x1
    h_box = y2 - y1
    cx, cy = x1 + w_box/2, y1 + h_box/2
    size = max(w_box, h_box) * (1 + pad)
    
    x1 = int((cx - size/2) * W)
    y1 = int((cy - size/2) * H)
    x2 = int((cx + size/2) * W)
    y2 = int((cy + size/2) * H)
    
    return max(0, x1), max(0, y1), min(W, x2), min(H, y2)


def extract_crops_mediapipe(frame, face_mesh):
    """Extract Face, Eyes, Mouth crops using MediaPipe."""
    H, W, _ = frame.shape
    
    # Defaults
    crops = {
        'global': cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE)),
        'face': np.zeros((TARGET_SIZE, TARGET_SIZE, 3), dtype=np.uint8),
        'eyes': np.zeros((TARGET_SIZE, TARGET_SIZE, 3), dtype=np.uint8),
        'mouth': np.zeros((TARGET_SIZE, TARGET_SIZE, 3), dtype=np.uint8)
    }
    
    if not MP_AVAILABLE or face_mesh is None:
        return extract_crops_fallback(frame)
    
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = face_mesh.process(rgb)
    
    if results.multi_face_landmarks:
        landmarks = results.multi_face_landmarks[0].landmark
        
        # Eyes
        eye_indices = [33, 133, 362, 263, 159, 145, 386, 374]
        x1, y1, x2, y2 = get_bbox_from_landmarks(landmarks, eye_indices, H, W, pad=0.5)
        if x2 > x1 and y2 > y1:
            crops['eyes'] = cv2.resize(frame[y1:y2, x1:x2], (TARGET_SIZE, TARGET_SIZE))
        
        # Mouth
        mouth_indices = [61, 291, 0, 17]
        x1, y1, x2, y2 = get_bbox_from_landmarks(landmarks, mouth_indices, H, W, pad=0.5)
        if x2 > x1 and y2 > y1:
            crops['mouth'] = cv2.resize(frame[y1:y2, x1:x2], (TARGET_SIZE, TARGET_SIZE))
        
        # Face
        all_indices = eye_indices + mouth_indices
        x1, y1, x2, y2 = get_bbox_from_landmarks(landmarks, all_indices, H, W, pad=1.5)
        if x2 > x1 and y2 > y1:
            try:
                crops['face'] = cv2.resize(frame[y1:y2, x1:x2], (TARGET_SIZE, TARGET_SIZE))
            except:
                pass
    else:
        return extract_crops_fallback(frame)
    
    return crops


def extract_crops_fallback(frame):
    """Fallback crop extraction without MediaPipe."""
    H, W, _ = frame.shape
    crops = {
        'global': cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE)),
        'face': np.zeros((TARGET_SIZE, TARGET_SIZE, 3), dtype=np.uint8),
        'eyes': np.zeros((TARGET_SIZE, TARGET_SIZE, 3), dtype=np.uint8),
        'mouth': np.zeros((TARGET_SIZE, TARGET_SIZE, 3), dtype=np.uint8)
    }
    
    # Center crop for face
    cy, cx = H // 2, W // 2
    half_size = min(H, W) // 4
    y1, y2 = max(0, cy - half_size), min(H, cy + half_size)
    x1, x2 = max(0, cx - half_size), min(W, cx + half_size)
    
    try:
        crops['face'] = cv2.resize(frame[y1:y2, x1:x2], (TARGET_SIZE, TARGET_SIZE))
        h_f = y2 - y1
        crops['eyes'] = cv2.resize(frame[y1:y1 + h_f//2, x1:x2], (TARGET_SIZE, TARGET_SIZE))
        crops['mouth'] = cv2.resize(frame[y1 + h_f//2:y2, x1:x2], (TARGET_SIZE, TARGET_SIZE))
    except:
        pass
    
    return crops


def calculate_optical_flow(prev_gray, curr_gray):
    """Calculate Farneback Optical Flow."""
    if prev_gray is None:
        return np.zeros((TARGET_SIZE, TARGET_SIZE, 2), dtype=np.float32)
    
    flow = cv2.calcOpticalFlowFarneback(
        prev_gray, curr_gray, None,
        pyr_scale=0.5, levels=3, winsize=15,
        iterations=3, poly_n=5, poly_sigma=1.2, flags=0
    )
    return flow


def process_video(video_path, output_dir, label_folder, face_mesh):
    """Process a single video and save .npz files."""
    cap = cv2.VideoCapture(video_path)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    if total_frames <= 0:
        cap.release()
        return 0
    
    # Sample frames uniformly
    indices = np.linspace(0, total_frames - 1, FRAMES_PER_VIDEO, dtype=int)
    
    video_name = os.path.splitext(os.path.basename(video_path))[0]
    prev_gray = None
    saved_count = 0
    
    for frame_idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        if not ret:
            continue
        
        frame = cv2.resize(frame, (720, 720))
        crops = extract_crops_mediapipe(frame, face_mesh)
        
        # Optical Flow
        curr_gray = cv2.cvtColor(crops['global'], cv2.COLOR_BGR2GRAY)
        curr_gray = cv2.resize(curr_gray, (TARGET_SIZE, TARGET_SIZE))
        flow = calculate_optical_flow(prev_gray, curr_gray)
        prev_gray = curr_gray
        
        # Save .npz
        out_path = os.path.join(output_dir, label_folder, f"{video_name}_frame_{frame_idx:04d}.npz")
        np.savez_compressed(
            out_path,
            face=crops['face'],
            eyes=crops['eyes'],
            mouth=crops['mouth'],
            flow=flow
        )
        saved_count += 1
    
    cap.release()
    return saved_count


def process_image(image_path, output_dir, label_folder, face_mesh):
    """Process a single image (FaceForensics C23 mode) and save .npz file."""
    frame = cv2.imread(image_path)
    if frame is None:
        return 0
    
    frame = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
    
    # For images, the "frame" IS the face (pre-cropped in FaceForensics)
    crops = {
        'face': frame,
        'eyes': cv2.resize(frame[64:128, :], (TARGET_SIZE, TARGET_SIZE)),
        'mouth': cv2.resize(frame[150:240, :], (TARGET_SIZE, TARGET_SIZE)),
    }
    
    # No optical flow for static images
    flow = np.zeros((TARGET_SIZE, TARGET_SIZE, 2), dtype=np.float32)
    
    image_name = os.path.splitext(os.path.basename(image_path))[0]
    out_path = os.path.join(output_dir, label_folder, f"{image_name}.npz")
    
    np.savez_compressed(
        out_path,
        face=crops['face'],
        eyes=crops['eyes'],
        mouth=crops['mouth'],
        flow=flow
    )
    return 1


def collect_files(input_dir):
    """Collect all video/image files with their labels."""
    files = []
    labels = []
    
    # Check for Real/Fake folder structure
    real_dir = os.path.join(input_dir, "Real")
    fake_dir = os.path.join(input_dir, "Fake")
    
    if os.path.exists(real_dir) or os.path.exists(fake_dir):
        # Standard folder structure
        for label_folder, label in [("Real", 0), ("Fake", 1)]:
            folder_path = os.path.join(input_dir, label_folder)
            if not os.path.exists(folder_path):
                continue
            
            for ext in IMAGE_EXTENSIONS + VIDEO_EXTENSIONS:
                found = glob.glob(os.path.join(folder_path, f"*{ext}"))
                files.extend(found)
                labels.extend([label_folder] * len(found))
    else:
        # Recursive search with label inference from path
        for ext in IMAGE_EXTENSIONS + VIDEO_EXTENSIONS:
            found = glob.glob(os.path.join(input_dir, "**", f"*{ext}"), recursive=True)
            for f in found:
                files.append(f)
                lower_path = f.lower()
                if "fake" in lower_path or "manipulated" in lower_path or "deepfake" in lower_path:
                    labels.append("Fake")
                else:
                    labels.append("Real")
    
    return files, labels


def main():
    parser = argparse.ArgumentParser(description="Preprocess dataset into .npz files")
    parser.add_argument("--input_dir", type=str, required=True, help="Path to raw dataset")
    parser.add_argument("--output_dir", type=str, default="Preprocessed_Dataset", help="Output directory")
    parser.add_argument("--max_files", type=int, default=20000, help="Maximum files to process (to avoid timeout)")
    parser.add_argument("--skip_mediapipe", action="store_true", help="Skip MediaPipe, use fast fallback crops")
    args = parser.parse_args()
    
    # Create output directories
    os.makedirs(os.path.join(args.output_dir, "Real"), exist_ok=True)
    os.makedirs(os.path.join(args.output_dir, "Fake"), exist_ok=True)
    
    # Collect files (STREAMING - not loading all into memory at once)
    print(f"Scanning {args.input_dir}...")
    files, labels = collect_files(args.input_dir)
    
    total_files = len(files)
    print(f"Found {total_files} files total.")
    
    # Limit to max_files to prevent timeout
    if total_files > args.max_files:
        print(f"Limiting to first {args.max_files} files to avoid timeout.")
        # Take balanced sample (half real, half fake if possible)
        real_indices = [i for i, l in enumerate(labels) if l == "Real"][:args.max_files // 2]
        fake_indices = [i for i, l in enumerate(labels) if l == "Fake"][:args.max_files // 2]
        selected = real_indices + fake_indices
        files = [files[i] for i in selected]
        labels = [labels[i] for i in selected]
        print(f"Selected {len(files)} files ({len(real_indices)} Real, {len(fake_indices)} Fake)")
    
    if len(files) == 0:
        print("No files found. Check your input_dir path.")
        return
    
    # Initialize MediaPipe (or skip for speed)
    face_mesh_context = None
    if MP_AVAILABLE and not args.skip_mediapipe:
        face_mesh_context = mp_face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5
        )
    else:
        print("Using FAST fallback mode (no MediaPipe face detection)")
    
    total_saved = 0
    errors = 0
    
    # Process in batches to manage memory
    BATCH_SIZE = 500
    for batch_start in range(0, len(files), BATCH_SIZE):
        batch_files = files[batch_start:batch_start + BATCH_SIZE]
        batch_labels = labels[batch_start:batch_start + BATCH_SIZE]
        
        for file_path, label_folder in tqdm(
            zip(batch_files, batch_labels), 
            total=len(batch_files), 
            desc=f"Batch {batch_start//BATCH_SIZE + 1}"
        ):
            try:
                ext = os.path.splitext(file_path)[1].lower()
                
                if ext in VIDEO_EXTENSIONS:
                    saved = process_video(file_path, args.output_dir, label_folder, face_mesh_context)
                else:
                    saved = process_image(file_path, args.output_dir, label_folder, face_mesh_context)
                
                total_saved += saved
            except Exception as e:
                errors += 1
                if errors < 10:
                    print(f"Error processing {file_path}: {e}")
        
        # Memory cleanup between batches
        import gc
        gc.collect()
        
        # Progress checkpoint
        print(f"Progress: {min(batch_start + BATCH_SIZE, len(files))}/{len(files)} files processed, {total_saved} saved")
    
    if face_mesh_context:
        face_mesh_context.close()
    
    print(f"\n{'='*60}")
    print(f"Preprocessing Complete!")
    print(f"Total .npz files created: {total_saved}")
    print(f"Errors: {errors}")
    print(f"Output directory: {args.output_dir}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
