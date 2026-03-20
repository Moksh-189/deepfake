import torch
from torch.utils.data import Dataset
import cv2
import numpy as np
import mediapipe as mp
import os
import glob
from tqdm import tqdm

try:
    import mediapipe as mp
    mp_face_mesh = mp.solutions.face_mesh
    MP_AVAILABLE = True
except:
    MP_AVAILABLE = False
    mp_face_mesh = None
    print("WARNING: MediaPipe not working. Using fallback crops.")

class HighFidelityDataset(Dataset):
    def __init__(self, video_paths, labels, sequence_length=60, transform=None):
        self.video_paths = video_paths
        self.labels = labels
        self.sequence_length = sequence_length
        self.transform = transform
        
        # Initialize FaceMesh once? No, not thread safe. Init in getitem or use context?
        # Simplest is init/close per video or keep one global? 
        # PyTorch dataloader workers are separate processes.
        
    def __len__(self):
        return len(self.video_paths)


def extract_crops(frame, face_mesh):
    """
    Extracts 4 patches: Global, Face, Eyes, Mouth.
    """
    H, W, _ = frame.shape
    
    # Default crops (Target 512x512)
    crops = {
        'global': cv2.resize(frame, (256, 256)),
        'face': np.zeros((256, 256, 3), dtype=np.uint8),
        'eyes': np.zeros((256, 256, 3), dtype=np.uint8),
        'mouth': np.zeros((256, 256, 3), dtype=np.uint8)
    }

    if MP_AVAILABLE and face_mesh:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_mesh.process(rgb)
        
        if results.multi_face_landmarks:
            landmarks = results.multi_face_landmarks[0].landmark
            
            # Helper to get bounding box from landmarks
            def get_bbox(indices, pad=0.2):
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
                
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(W, x2), min(H, y2)
                
                return x1, y1, x2, y2

            # 2. Eyes (Left: 33, Right: 263 approx centers)
            eye_indices = [33, 133, 362, 263, 159, 145, 386, 374] 
            x1, y1, x2, y2 = get_bbox(eye_indices, pad=0.5)
            if x2 > x1 and y2 > y1:
                crops['eyes'] = cv2.resize(frame[y1:y2, x1:x2], (256, 256))
                
            # 3. Mouth
            mouth_indices = [61, 291, 0, 17]
            x1, y1, x2, y2 = get_bbox(mouth_indices, pad=0.5)
            if x2 > x1 and y2 > y1:
                crops['mouth'] = cv2.resize(frame[y1:y2, x1:x2], (256, 256))
                
            # 4. Face (Generic)
            all_indices = eye_indices + mouth_indices
            x1, y1, x2, y2 = get_bbox(all_indices, pad=1.5) 
            if x2 > x1 and y2 > y1:
                try:
                    crops['face'] = cv2.resize(frame[y1:y2, x1:x2], (256, 256))
                except:
                   pass # Zero fallback
                
            return crops
    
    # Fallback if MP failed or no face found
    # Center Crop for Face
    cy, cx = H // 2, W // 2
    half_size = min(H, W) // 4
    y1, y2 = max(0, cy - half_size), min(H, cy + half_size)
    x1, x2 = max(0, cx - half_size), min(W, cx + half_size)
    
    try:
        crops['face'] = cv2.resize(frame[y1:y2, x1:x2], (256, 256))
        
        # Approx Eyes (Top half of face crop)
        h_f, w_f = y2-y1, x2-x1
        crops['eyes'] = cv2.resize(frame[y1 : y1 + h_f//2, x1:x2], (256, 256))
        
        # Approx Mouth (Bottom half of face crop)
        crops['mouth'] = cv2.resize(frame[y1 + h_f//2 : y2, x1:x2], (256, 256))
    except:
        pass
        
    return crops

class HighFidelityDataset(Dataset):
    def __init__(self, video_paths, labels, sequence_length=60, transform=None):
        self.video_paths = video_paths
        self.labels = labels
        self.sequence_length = sequence_length
        self.transform = transform
        
    def __len__(self):
        return len(self.video_paths)

    def __getitem__(self, idx):
        video_path = self.video_paths[idx]
        label = self.labels[idx]
        
        # --- IMAGE MODE (FaceForensics C23) ---
        if video_path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
            # Read image once
            frame = cv2.imread(video_path)
            if frame is None:
                # Corrupt image? Return zeros
                frame = np.zeros((256, 256, 3), dtype=np.uint8)
            
            # Resize entire image to 256x256 (Already cropped face)
            frame = cv2.resize(frame, (256, 256))
            
            # Create a "static video" by repeating the frame
            # Dimensions: (T, C, H, W)
            img_tensor = self.transform(frame) if self.transform else torch.from_numpy(frame).permute(2,0,1)
            
            # Prepare patches (All same since static)
            # FaceForensics C23 is usually just the face. 
            # We can use the whole image as 'global' and 'face'.
            # Eyes/Mouth might be irrelevant or we can center crop them blindly.
            
            H, W = 256, 256
            # Blind crops for static face
            # Eyes: Top half (approx)
            eyes = frame[64:128, :] 
            eyes = cv2.resize(eyes, (256, 256))
            eyes_tensor = self.transform(eyes) if self.transform else torch.from_numpy(eyes).permute(2,0,1)
            
            # Mouth: Bottom half (approx)
            mouth = frame[150:240, :]
            mouth = cv2.resize(mouth, (256, 256))
            mouth_tensor = self.transform(mouth) if self.transform else torch.from_numpy(mouth).permute(2,0,1)
            
            # Stack into sequence
            T = self.sequence_length
            tensor_batches = {
                'global': img_tensor.unsqueeze(0).repeat(T, 1, 1, 1),
                'face':   img_tensor.unsqueeze(0).repeat(T, 1, 1, 1), # Same as global for C23 crops
                'eyes':   eyes_tensor.unsqueeze(0).repeat(T, 1, 1, 1),
                'mouth':  mouth_tensor.unsqueeze(0).repeat(T, 1, 1, 1),
                'flow':   torch.zeros(T, 2, 256, 256) # No motion in static image
            }
            
            return tensor_batches, label

        # --- VIDEO MODE (Original) ---
        cap = cv2.VideoCapture(video_path)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total_frames <= 0: total_frames = 300 # Fallback
        
        # Sampling
        indices = np.linspace(0, total_frames - 1, self.sequence_length, dtype=int)
        
        tensor_batches = {
            'global': [], 'face': [], 'eyes': [], 'mouth': [], 'flow': []
        }
        
        prev_gray = None
        
        if MP_AVAILABLE:
            with mp_face_mesh.FaceMesh(
                static_image_mode=True, 
                max_num_faces=1, 
                refine_landmarks=True, 
                min_detection_confidence=0.5
            ) as face_mesh:
                
                for frame_idx in indices:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                    ret, frame = cap.read()
                    if not ret:
                        frame = np.zeros((720, 720, 3), dtype=np.uint8)
                    
                    frame = cv2.resize(frame, (720, 720)) 
                    crops = extract_crops(frame, face_mesh)
                    
                    # Flow Calculation
                    curr_gray = cv2.cvtColor(crops['global'], cv2.COLOR_BGR2GRAY)
                    curr_gray_small = cv2.resize(curr_gray, (256, 256)) # 256x256 for speed
                    
                    if prev_gray is None:
                        flow = np.zeros((256, 256, 2), dtype=np.float32)
                    else:
                        flow = cv2.calcOpticalFlowFarneback(prev_gray, curr_gray_small, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                    
                    prev_gray = curr_gray_small
                    tensor_batches['flow'].append(torch.from_numpy(flow).permute(2, 0, 1).float()) # (C, H, W)
                    
                    for key in ['global', 'face', 'eyes', 'mouth']:
                        img = crops[key]
                        if self.transform:
                            img = self.transform(img) 
                        tensor_batches[key].append(img)
        else:
            # Fallback Loop
            for frame_idx in indices:
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ret, frame = cap.read()
                if not ret:
                    frame = np.zeros((720, 720, 3), dtype=np.uint8)
                
                frame = cv2.resize(frame, (720, 720)) 
                crops = extract_crops(frame, None)
                
                # Flow Calculation
                curr_gray = cv2.cvtColor(crops['global'], cv2.COLOR_BGR2GRAY)
                curr_gray_small = cv2.resize(curr_gray, (256, 256))
                
                if prev_gray is None:
                    flow = np.zeros((256, 256, 2), dtype=np.float32)
                else:
                    flow = cv2.calcOpticalFlowFarneback(prev_gray, curr_gray_small, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                
                prev_gray = curr_gray_small
                tensor_batches['flow'].append(torch.from_numpy(flow).permute(2, 0, 1).float())
                
                for key in ['global', 'face', 'eyes', 'mouth']:
                    img = crops[key]
                    if self.transform:
                        img = self.transform(img) 
                    tensor_batches[key].append(img)

                    
        cap.release()
        
        # Stack: (T, C, H, W)
        for key in tensor_batches:
            if len(tensor_batches[key]) > 0:
                tensor_batches[key] = torch.stack(tensor_batches[key])
            else:
                # Emergency blank
                if key == 'flow':
                    tensor_batches[key] = torch.zeros(self.sequence_length, 2, 256, 256)
                else:
                    tensor_batches[key] = torch.zeros(self.sequence_length, 3, 256, 256)
                
        return tensor_batches, label

def collect_dataset(root_dir="vids"):
    # Check if local vids exists, if not use original C: drive path
    if not os.path.exists(root_dir) or not os.listdir(root_dir):
        # Fallback to absolute path on C: drive
        original_path = r"c:\Users\Moksh Reddy\Desktop\CyberSecurity & Digital Trust\vids"
        if os.path.exists(original_path):
            print(f"Local '{root_dir}' not found. Using dataset at: {original_path}")
            root_dir = original_path
        else:
            print(f"Dataset not found at '{root_dir}' or '{original_path}'")
            return [], []

    # 1. Look for VIDEOS first
    real_vids = glob.glob(os.path.join(root_dir, "Real", "*.mp4"))
    fake_vids = glob.glob(os.path.join(root_dir, "Fake", "*.mp4"))
    
    paths = real_vids + fake_vids
    labels = [0]*len(real_vids) + [1]*len(fake_vids)
    
    if len(paths) > 0:
        return paths, labels

    # 2. If no videos in subfolders, try flat video scan
    all_vids = glob.glob(os.path.join(root_dir, "*.mp4")) + glob.glob(os.path.join(root_dir, "*.avi"))
    if len(all_vids) > 0:
        print(f"Found {len(all_vids)} videos in flat directory.")
        for vid in all_vids:
            name = os.path.basename(vid).lower()
            paths.append(vid)
            if "fake" in name or "deepfake" in name or "manipulated" in name:
                labels.append(1)
            else:
                labels.append(0) # Default to Real
        return paths, labels

    # 3. If no videos, look for IMAGES (FaceForensics++ mode)
    print("No videos found. Searching for images (FaceForensics++ mode)...")
    # FaceForensics typically has train/test/val folders or just Real/Fake
    # Try recursive scan for images
    image_extensions = ['*.png', '*.jpg', '*.jpeg', '*.bmp']
    all_images = []
    for ext in image_extensions:
        all_images.extend(glob.glob(os.path.join(root_dir, "**", ext), recursive=True))
    
    if len(all_images) == 0:
        print("No images found either.")
        return [], []
        
    print(f"Found {len(all_images)} images. Treating as static samples.")
    
    # Labeling logic for FaceForensics / generic images
    for img in all_images:
        paths.append(img)
        # Check parent folder name or filename
        lower_path = img.lower()
        if "fake" in lower_path or "manipulated" in lower_path or "neuraltextures" in lower_path or "deepfakes" in lower_path:
            labels.append(1)
        else:
            labels.append(0)
            
    return paths, labels


# ==============================================================================
# OPTIMIZED DATASET (Phase 2 - Loads Pre-processed .npz files)
# ==============================================================================

class OptimizedForensicDataset(Dataset):
    """
    Ultra-fast dataset for loading pre-processed .npz files.
    No MediaPipe, no OpenCV processing, no CPU overhead.
    """
    def __init__(self, npz_paths, labels, transform=None):
        self.npz_paths = npz_paths
        self.labels = labels
        self.transform = transform
        
    def __len__(self):
        return len(self.npz_paths)
    
    def __getitem__(self, idx):
        npz_path = self.npz_paths[idx]
        label = self.labels[idx]
        
        # Load .npz file (INSTANT - no processing)
        data = np.load(npz_path)
        
        # Convert to tensors
        face = torch.from_numpy(data['face']).permute(2, 0, 1).float() / 255.0
        eyes = torch.from_numpy(data['eyes']).permute(2, 0, 1).float() / 255.0
        mouth = torch.from_numpy(data['mouth']).permute(2, 0, 1).float() / 255.0
        flow = torch.from_numpy(data['flow']).permute(2, 0, 1).float()
        
        # Normalize (ImageNet stats)
        mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
        std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
        
        face = (face - mean) / std
        eyes = (eyes - mean) / std
        mouth = (mouth - mean) / std
        
        # For NPZ mode, we don't have a sequence - expand to fake sequence length
        # The model expects (T, C, H, W) but we have single frames
        # Stack same frame 8 times to match model expectation
        T = 8
        tensor_batches = {
            'global': face.unsqueeze(0).repeat(T, 1, 1, 1),
            'face': face.unsqueeze(0).repeat(T, 1, 1, 1),
            'eyes': eyes.unsqueeze(0).repeat(T, 1, 1, 1),
            'mouth': mouth.unsqueeze(0).repeat(T, 1, 1, 1),
            'flow': flow.unsqueeze(0).repeat(T, 1, 1, 1)
        }
        
        return tensor_batches, label


def collect_npz_dataset(root_dir):
    """
    Collect pre-processed .npz files from Preprocessed_Dataset folder.
    
    Expected structure:
        root_dir/
            Real/
                file1.npz
                file2.npz
            Fake/
                file3.npz
    """
    real_files = glob.glob(os.path.join(root_dir, "Real", "*.npz"))
    fake_files = glob.glob(os.path.join(root_dir, "Fake", "*.npz"))
    
    paths = real_files + fake_files
    labels = [0] * len(real_files) + [1] * len(fake_files)
    
    print(f"[NPZ Mode] Found {len(real_files)} Real, {len(fake_files)} Fake samples.")
    
    return paths, labels

