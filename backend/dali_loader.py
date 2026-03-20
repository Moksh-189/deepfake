import torch
import numpy as np
import os
import random
try:
    from nvidia.dali import pipeline_def
    import nvidia.dali.fn as fn
    import nvidia.dali.types as types
    from nvidia.dali.plugin.pytorch import DALIGenericIterator
    DALI_AVAILABLE = True
except ImportError:
    DALI_AVAILABLE = False

from forensic_v2_data import extract_crops, mp_face_mesh

class ExternalInputIterator:
    def __init__(self, video_paths, labels, sequence_length=60):
        self.video_paths = video_paths
        self.labels = labels
        self.sequence_length = sequence_length
        self.n = len(video_paths)

    def __iter__(self):
        self.i = 0
        return self

    def __next__(self):
        if self.i >= self.n:
            raise StopIteration
        
        # We return the filename to DALI readers.video
        # Actually readers.video expects list of filenames
        # But we want to shuffle?
        # DALI VideoReader handles list of files directly if passed.
        # So we might not need ExternalInputIterator for the reader itself if we pass files list.
        pass

try:
    import cupy as cp
    CUPY_AVAILABLE = True
except ImportError:
    CUPY_AVAILABLE = False

def crop_wrapper(frame_batch):
    """
    Wrapper for DALI PythonFunction.
    Input: Batch of GPU/CPU frames (NHWC)
    Output: Tuple of Batches (Global, Face, Eyes, Mouth, Flow)
    """
    if CUPY_AVAILABLE and hasattr(frame_batch, '__cuda_array_interface__'):
        # Transfer to CPU for MediaPipe
        frame_batch = cp.asnumpy(frame_batch)
    elif hasattr(frame_batch, 'cpu'):
         # Torch tensor?
         frame_batch = frame_batch.cpu().numpy()
         
    # Ensure numpy
    frame_batch = np.array(frame_batch)
    
    t, h, w, c = frame_batch.shape
    
    out_global = []
    out_face = []
    out_eyes = []
    out_mouth = []
    out_flow = []
    
    # Initialize MP (Expensive per call? Need persistent?)
    # Context manager inside here is slow. 
    # Use global or simple crop fallback?
    # Let's use simple resize for DALI speed proof-of-concept for now to avoid massive lag.
    # OR try to run MP.
    
    with mp_face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1) as face_mesh:
        prev_gray = None
        for i in range(t):
            frame = frame_batch[i] # H, W, C (RGB) -> need to verify BGR/RGB
            # DALI usually outputs RGB. extract_crops expects BGR (OpenCV)
            frame_bgr = frame[..., ::-1].copy() # RGB to BGR
            
            # Extract
            crops = extract_crops(frame_bgr, face_mesh)
            
            # Flow
            curr_gray = cv2.cvtColor(crops['global'], cv2.COLOR_BGR2GRAY)
            curr_gray_small = cv2.resize(curr_gray, (256, 256))
            if prev_gray is None:
                flow = np.zeros((2, 256, 256), dtype=np.float32)
            else:
                flow_cv = cv2.calcOpticalFlowFarneback(prev_gray, curr_gray_small, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                flow = flow_cv.transpose(2, 0, 1) # (2, H, W)
            prev_gray = curr_gray_small
            
            out_global.append(crops['global'].transpose(2, 0, 1)) # C, H, W
            out_face.append(crops['face'].transpose(2, 0, 1))
            out_eyes.append(crops['eyes'].transpose(2, 0, 1))
            out_mouth.append(crops['mouth'].transpose(2, 0, 1))
            out_flow.append(flow)

    return (np.stack(out_global).astype(np.float32), 
            np.stack(out_face).astype(np.float32),
            np.stack(out_eyes).astype(np.float32),
            np.stack(out_mouth).astype(np.float32),
            np.stack(out_flow).astype(np.float32))

import cv2

@pipeline_def
def deepfake_pipeline(video_files, labels, sequence_length):
    # DALI Video Reader
    # Returns (video, label) when labels are provided
    videos, video_labels = fn.readers.video(filenames=video_files, labels=labels, sequence_length=sequence_length, shard_id=0, num_shards=1, random_shuffle=True, name="reader", device="gpu")
    
    vid_data = videos
    # Use Python Function map
    processed = fn.python_function(vid_data, function=crop_wrapper, num_outputs=5) 
    
    return processed[0], processed[1], processed[2], processed[3], processed[4], video_labels

class ForensicDaliLoader:
    def __init__(self, video_paths, labels, batch_size=2, sequence_length=60, device_id=0):
        if not DALI_AVAILABLE:
            raise ImportError("DALI not installed.")
            
        self.pipe = deepfake_pipeline(batch_size=batch_size, num_threads=2, device_id=device_id, 
                                      video_files=video_paths, labels=labels, sequence_length=sequence_length)
        self.pipe.build()
        self.iterator = DALIGenericIterator(self.pipe, ['global', 'face', 'eyes', 'mouth', 'flow', 'label'], size=len(video_paths))
        
    def __len__(self):
        return self.iterator.size
        
    def __iter__(self):
        return self.iterator
