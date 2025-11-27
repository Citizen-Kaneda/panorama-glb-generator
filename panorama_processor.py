# Auto-install opencv if not present
try:
    import cv2
except ImportError:
    import subprocess
    import sys
    print("Installing opencv-python...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "opencv-python"])
    import cv2

import numpy as np
import os
import logging
import time
from typing import List, Tuple, Optional
import cv2
from PIL import Image

logger = logging.getLogger(__name__)

class PanoramaProcessor:
    def __init__(self):
        """Initialize with optimized settings for fast processing"""
        self.stitcher = cv2.Stitcher.create(cv2.Stitcher_PANORAMA)
        self.stitcher.setPanoConfidenceThresh(0.1)
        self.position_hints = None
        self.force_generation = True
        self.processing_status_callback = None  # Callback to update status during stitching
        
    def set_status_callback(self, callback):
        """Set callback to update processing status during pairwise stitching"""
        self.processing_status_callback = callback
    
    def create_single_image_patch_panorama(self, image_paths, session_id, num_images=35):
        """
        Create an equirectangular panorama canvas sized for num_images,
        with the first image placed as a patch, and fill rest with neutral background.
        Useful for testing geometry before stitching multiple images.
        
        Args:
            image_paths: List of image file paths
            session_id: Session ID for output
            num_images: Total number of images expected (for canvas sizing)
        
        Returns:
            Path to the created panorama PNG
        """
        try:
            if not image_paths:
                raise ValueError("No images provided")
            
            # Canvas size: 10000×5000 pixels for equirectangular panorama
            # This provides ~286 pixels per image for 35 images
            canvas_width = 10000
            canvas_height = 5000
            
            # Create neutral grey background
            canvas = np.ones((canvas_height, canvas_width, 3), dtype=np.uint8) * 128
            logger.info(f"Created equirectangular canvas: {canvas_width}×{canvas_height}")
            
            # Load first image
            first_image_path = image_paths[0]
            first_img = cv2.imread(first_image_path)
            if first_img is None:
                raise ValueError(f"Could not load image: {first_image_path}")
            
            logger.info(f"Loaded first image: {first_image_path}, size: {first_img.shape}")
            
            # Calculate patch size: 1/num_images of canvas width, and proportional height
            patch_width = canvas_width // num_images
            # Keep aspect ratio of original image
            img_h, img_w = first_img.shape[:2]
            aspect_ratio = img_h / img_w
            patch_height = int(patch_width * aspect_ratio)
            
            # Clamp patch height to reasonable bounds (don't go beyond canvas height)
            patch_height = min(patch_height, canvas_height // 2)
            
            logger.info(f"Patch size: {patch_width}×{patch_height}")
            
            # Resize image to patch size
            resized_img = cv2.resize(first_img, (patch_width, patch_height))
            
            # Place patch at front-center of panorama (approximately at u=0.5, v=0.5)
            # u=0.5 means horizontally centered
            # v=0.5 means vertically centered
            x_offset = (canvas_width // 2) - (patch_width // 2)
            y_offset = (canvas_height // 2) - (patch_height // 2)
            
            # Ensure offsets are within bounds
            x_offset = max(0, min(x_offset, canvas_width - patch_width))
            y_offset = max(0, min(y_offset, canvas_height - patch_height))
            
            logger.info(f"Placing patch at position: ({x_offset}, {y_offset})")
            
            # Place the patch on the canvas
            canvas[y_offset:y_offset+patch_height, x_offset:x_offset+patch_width] = resized_img
            
            logger.info(f"Patch placed successfully on canvas")
            
            # Save as PNG
            output_dir = os.path.join("uploads", session_id)
            os.makedirs(output_dir, exist_ok=True)
            panorama_path = os.path.join(output_dir, "stitched_panorama.png")
            
            cv2.imwrite(panorama_path, canvas, [cv2.IMWRITE_PNG_COMPRESSION, 6])
            logger.info(f"Single-image patch panorama saved: {panorama_path}")
            
            return panorama_path
            
        except Exception as e:
            logger.error(f"Error creating single-image patch panorama: {str(e)}")
            raise
        
    def downscale_images(self, image_paths, target_size=(960, 540)):
        """Fast OpenCV-based image downscaling"""
        images = []
        logger.info(f"Downscaling {len(image_paths)} images to {target_size}")
        
        for i, path in enumerate(image_paths):
            try:
                img = cv2.imread(path)
                if img is None:
                    logger.warning(f"Could not load image: {path}")
                    continue
                
                resized = cv2.resize(img, target_size, interpolation=cv2.INTER_AREA)
                images.append(resized)
                
                if i % 5 == 0:
                    logger.info(f"Processed {i+1}/{len(image_paths)} images")
                    
            except Exception as e:
                logger.error(f"Error processing image {path}: {str(e)}")
                continue
        
        logger.info(f"Successfully processed {len(images)} images")
        return images
    
    def stitch_panorama(self, image_arrays, session_id, image_paths=None, processing_status=None):
        """
        Stitch images using pairwise sequential stitching for large sets
        Generates intermediate panoramas and GLBs for live visualization
        """
        try:
            logger.info(f"Starting pairwise sequential stitching for {len(image_arrays)} images")
            
            if len(image_arrays) >= 20:
                # Use pairwise sequential stitching for 20+ images
                return self._pairwise_sequential_stitch(image_arrays, session_id, processing_status)
            else:
                # Fallback to regular stitching for smaller sets
                status, panorama = self.stitcher.stitch(image_arrays)
                if status == cv2.Stitcher_OK:
                    return self._save_panorama(panorama, session_id)
                else:
                    return self._intelligent_fallback(image_arrays, session_id)
            
        except Exception as e:
            logger.error(f"Error in panorama stitching: {str(e)}")
            return self._emergency_blend(image_arrays, session_id)
    
    def _pairwise_sequential_stitch(self, image_arrays, session_id, processing_status):
        """
        Stitch images incrementally: 1+2, then +3, then +4, etc.
        After each addition, save intermediate panorama and generate GLB for live preview
        """
        try:
            if len(image_arrays) < 2:
                return self._save_panorama(image_arrays[0], session_id)
            
            # Start with first two images
            logger.info("Starting with images 1+2")
            status, result = self.stitcher.stitch(image_arrays[:2])
            
            if status != cv2.Stitcher_OK:
                logger.warning("Initial pair stitch failed, trying SCANS mode")
                scans_stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
                scans_stitcher.setPanoConfidenceThresh(0.05)
                status, result = scans_stitcher.stitch(image_arrays[:2])
                if status != cv2.Stitcher_OK:
                    return self._emergency_blend(image_arrays, session_id)
            
            # Incrementally add remaining images
            for i in range(2, len(image_arrays)):
                logger.info(f"Adding image {i+1}/{len(image_arrays)}")
                
                # Try to stitch current result with next image
                status, new_result = self.stitcher.stitch([result, image_arrays[i]])
                
                if status == cv2.Stitcher_OK:
                    result = new_result
                else:
                    # If single stitch fails, try just concatenating
                    logger.warning(f"Failed to stitch image {i+1}, using blend")
                    result = self._blend_images(result, image_arrays[i])
                
                # Save intermediate panorama and generate GLB for live preview
                if (i + 1) % 3 == 0 or i == len(image_arrays) - 1:  # Save every 3 or at end
                    intermediate_path = self._save_intermediate_panorama(result, session_id, i + 1)
                    
                    # Generate intermediate GLB with current panorama
                    try:
                        from glb_generator import GLBGenerator
                        glb_gen = GLBGenerator()
                        glb_gen.create_panoramic_glb(intermediate_path, session_id)
                        logger.info(f"Intermediate GLB generated after {i+1} images")
                    except Exception as e:
                        logger.warning(f"Could not generate intermediate GLB: {str(e)}")
                    
                    # Update processing status if callback provided
                    if processing_status is not None:
                        progress = int((i + 1) / len(image_arrays) * 100)
                        processing_status['progress'] = progress
                        processing_status['message'] = f'Stitching image {i+1}/{len(image_arrays)}'
                        logger.info(f"Stitching progress: {i+1}/{len(image_arrays)}")
            
            # Save final panorama
            final_path = self._save_panorama(result, session_id)
            logger.info("Pairwise sequential stitching completed")
            return final_path
            
        except Exception as e:
            logger.error(f"Pairwise sequential stitching failed: {str(e)}")
            return self._emergency_blend(image_arrays, session_id)
    
    def _blend_images(self, img1, img2):
        """Simple blend two images by overlapping them"""
        try:
            h1, w1 = img1.shape[:2]
            h2, w2 = img2.shape[:2]
            
            # Resize img2 to match height
            if h2 != h1:
                img2 = cv2.resize(img2, (int(w2 * h1 / h2), h1))
            
            # Overlap region
            overlap = min(100, w1 // 4, w2 // 4)
            
            # Create output canvas
            out_h = max(h1, img2.shape[0])
            out_w = w1 + img2.shape[1] - overlap
            output = np.zeros((out_h, out_w, 3), dtype=np.uint8)
            
            # Place first image
            output[:h1, :w1] = img1
            
            # Blend and place second image
            for x in range(overlap):
                alpha = x / overlap
                output[:img2.shape[0], w1-overlap+x] = (
                    (1-alpha) * img1[:img2.shape[0], w1-overlap+x].astype(np.float32) +
                    alpha * img2[:img2.shape[0], x].astype(np.float32)
                ).astype(np.uint8)
            
            # Place remaining part of second image
            output[:img2.shape[0], w1-overlap+overlap:] = img2[:img2.shape[0], overlap:]
            
            return output
        except Exception as e:
            logger.error(f"Blend failed: {str(e)}")
            # Fallback: simple concatenation
            return np.hstack([img1, img2])
    
    def _save_intermediate_panorama(self, panorama, session_id, image_count):
        """Save intermediate panorama during stitching"""
        output_dir = os.path.join("uploads", session_id)
        os.makedirs(output_dir, exist_ok=True)
        panorama_path = os.path.join(output_dir, "stitched_panorama_intermediate.png")
        
        cv2.imwrite(panorama_path, panorama, [cv2.IMWRITE_PNG_COMPRESSION, 6])
        logger.info(f"Intermediate panorama saved ({image_count} images): {panorama_path}")
        return panorama_path
    
    def _save_panorama(self, panorama, session_id):
        """Save final panorama as lossless PNG"""
        output_dir = os.path.join("uploads", session_id)
        os.makedirs(output_dir, exist_ok=True)
        panorama_path = os.path.join(output_dir, "stitched_panorama.png")
        
        cv2.imwrite(panorama_path, panorama, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        logger.info(f"Final panorama saved: {panorama_path}")
        return panorama_path
    
    def _intelligent_fallback(self, image_arrays, session_id):
        """Multi-stage intelligent fallback system"""
        logger.info("Starting intelligent fallback process")
        
        try:
            scans_stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
            scans_stitcher.setPanoConfidenceThresh(0.05)
            status, panorama = scans_stitcher.stitch(image_arrays)
            
            if status == cv2.Stitcher_OK:
                logger.info("SCANS mode fallback successful")
                return self._save_panorama(panorama, session_id)
        except Exception as e:
            logger.warning(f"SCANS fallback failed: {str(e)}")
        
        return self._emergency_blend(image_arrays, session_id)
    
    def _emergency_blend(self, image_arrays, session_id):
        """Emergency fallback using blended concatenation"""
        try:
            logger.info("Creating emergency blended panorama")
            
            if len(image_arrays) < 2:
                return self._save_panorama(image_arrays[0], session_id)
            
            images_to_use = image_arrays[:min(6, len(image_arrays))]
            
            # Calculate dimensions
            max_height = max(img.shape[0] for img in images_to_use)
            total_width = sum(img.shape[1] for img in images_to_use) - (len(images_to_use) - 1) * 50
            
            # Create canvas
            canvas = np.zeros((max_height, int(total_width), 3), dtype=np.uint8)
            
            # Place images with overlap
            x_offset = 0
            for i, img in enumerate(images_to_use):
                h, w = img.shape[:2]
                
                if h != max_height:
                    img = cv2.resize(img, (int(w * max_height / h), max_height))
                    w = img.shape[1]
                
                if i == 0:
                    canvas[:h, :w] = img
                    x_offset = w - 50
                else:
                    end_x = min(int(x_offset + w), int(total_width))
                    actual_w = end_x - int(x_offset)
                    
                    if actual_w > 0:
                        if actual_w != w:
                            img = cv2.resize(img, (actual_w, max_height))
                        canvas[:h, int(x_offset):end_x] = img[:h, :actual_w]
                        x_offset = end_x - 50
            
            logger.info("Emergency blend completed")
            return self._save_panorama(canvas, session_id)
            
        except Exception as e:
            logger.error(f"Emergency blend failed: {str(e)}")
            simple_result = np.hstack(image_arrays[:3])
            return self._save_panorama(simple_result, session_id)
