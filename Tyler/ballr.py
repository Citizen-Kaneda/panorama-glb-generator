"""
Ballr Image Positioning using OpenCV Stitcher
Uses proper parallax-aware seam-finding and multi-band blending
for drone panoramas where camera is offset from rotation center
"""

import numpy as np
import cv2
from PIL import Image
from PIL.ExifTags import TAGS
import logging
import os
from typing import List, Dict, Tuple, Optional
import json
import re

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class BallerPositioner:
    """
    Creates equirectangular panoramas from drone images using OpenCV's Stitcher.
    Handles parallax from camera offset, seam-finding, and multi-band blending.
    """
    
    def __init__(self, output_size: Tuple[int, int] = (4096, 2048)):
        self.output_size = output_size  # (width, height) for equirectangular output
        
    def extract_orientation_from_exif(self, image_path: str) -> Dict:
        """
        Extract pitch, yaw, roll from EXIF data
        Different cameras store this differently
        """
        try:
            img = Image.open(image_path)
            exifdata = img.getexif()
            
            orientation = {
                'pitch': 0.0,
                'yaw': 0.0,
                'roll': 0.0,
                'fov': 60.0,
                'width': img.width,
                'height': img.height
            }
            
            if not exifdata:
                logger.warning(f"No EXIF data in {image_path}")
                return orientation
            
            for tag_id, value in exifdata.items():
                tag = TAGS.get(tag_id, tag_id)
                
                if tag == 'Orientation':
                    if value == 3:
                        orientation['roll'] = 180
                    elif value == 6:
                        orientation['roll'] = 90
                    elif value == 8:
                        orientation['roll'] = -90
                
                elif tag == 'GPSInfo':
                    gps_info = value
                    if isinstance(gps_info, dict):
                        if 'GPSImgDirection' in gps_info:
                            orientation['yaw'] = float(gps_info['GPSImgDirection'])
                        if 'GPSDestBearing' in gps_info:
                            orientation['yaw'] = float(gps_info['GPSDestBearing'])
            
            description = exifdata.get(270, '')
            if description and '{' in str(description):
                try:
                    json_str = str(description)[str(description).index('{'):]
                    json_data = json.loads(json_str)
                    orientation['pitch'] = json_data.get('pitch', orientation['pitch'])
                    orientation['yaw'] = json_data.get('yaw', orientation['yaw'])
                    orientation['roll'] = json_data.get('roll', orientation['roll'])
                    orientation['fov'] = json_data.get('fov', orientation['fov'])
                except:
                    pass
            
            maker_note = exifdata.get(37500, b'')
            if maker_note:
                try:
                    note_str = str(maker_note)
                    if 'pitch' in note_str.lower():
                        pitch_match = re.search(r'pitch[:\s]*([+-]?\d+\.?\d*)', note_str.lower())
                        if pitch_match:
                            orientation['pitch'] = float(pitch_match.group(1))
                    if 'yaw' in note_str.lower():
                        yaw_match = re.search(r'yaw[:\s]*([+-]?\d+\.?\d*)', note_str.lower())
                        if yaw_match:
                            orientation['yaw'] = float(yaw_match.group(1))
                except:
                    pass
            
            logger.info(f"Extracted orientation from {os.path.basename(image_path)}: "
                       f"pitch={orientation['pitch']:.1f}, yaw={orientation['yaw']:.1f}, "
                       f"roll={orientation['roll']:.1f}")
            
            return orientation
            
        except Exception as e:
            logger.error(f"Error extracting EXIF from {image_path}: {e}")
            return {
                'pitch': 0.0,
                'yaw': 0.0,
                'roll': 0.0,
                'fov': 60.0,
                'width': 1920,
                'height': 1080
            }
    
    def sort_images_by_yaw(self, image_paths: List[str]) -> List[str]:
        """
        Sort images by their yaw angle for optimal stitching order
        """
        images_with_yaw = []
        for path in image_paths:
            orientation = self.extract_orientation_from_exif(path)
            images_with_yaw.append((path, orientation['yaw']))
        
        images_with_yaw.sort(key=lambda x: x[1])
        return [img[0] for img in images_with_yaw]
    
    def stitch_with_opencv(self, image_paths: List[str]) -> Optional[np.ndarray]:
        """
        Use OpenCV's Stitcher for proper parallax-aware stitching.
        Handles feature matching, homography estimation, seam-finding, and blending.
        """
        logger.info(f"Loading {len(image_paths)} images for OpenCV stitching...")
        
        images = []
        for path in image_paths:
            img = cv2.imread(path)
            if img is None:
                logger.warning(f"Could not load {path}")
                continue
            
            # Resize large images to reduce memory usage (2GB RAM constraint)
            max_dim = 2000
            h, w = img.shape[:2]
            if max(h, w) > max_dim:
                scale = max_dim / max(h, w)
                img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                logger.info(f"Resized {os.path.basename(path)} to {img.shape[1]}x{img.shape[0]}")
            
            images.append(img)
        
        if len(images) < 2:
            logger.error("Need at least 2 valid images for stitching")
            return None
        
        logger.info(f"Attempting OpenCV stitch with {len(images)} images...")
        
        # Try PANORAMA mode first (handles 360° with cylindrical/spherical projection)
        stitcher = cv2.Stitcher.create(cv2.Stitcher_PANORAMA)
        
        # Configure for better results with drone images
        stitcher.setPanoConfidenceThresh(0.5)  # Lower threshold for drone images
        
        status, panorama = stitcher.stitch(images)
        
        if status == cv2.Stitcher_OK:
            logger.info(f"OpenCV stitch successful! Output size: {panorama.shape[1]}x{panorama.shape[0]}")
            return panorama
        elif status == cv2.Stitcher_ERR_NEED_MORE_IMGS:
            logger.warning("OpenCV: Need more images, trying SCANS mode...")
        elif status == cv2.Stitcher_ERR_HOMOGRAPHY_EST_FAIL:
            logger.warning("OpenCV: Homography estimation failed, trying SCANS mode...")
        elif status == cv2.Stitcher_ERR_CAMERA_PARAMS_ADJUST_FAIL:
            logger.warning("OpenCV: Camera params adjustment failed, trying SCANS mode...")
        
        # Fallback to SCANS mode (better for document-like sequences)
        stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
        stitcher.setPanoConfidenceThresh(0.3)
        
        status, panorama = stitcher.stitch(images)
        
        if status == cv2.Stitcher_OK:
            logger.info(f"OpenCV SCANS stitch successful! Output size: {panorama.shape[1]}x{panorama.shape[0]}")
            return panorama
        
        logger.error(f"OpenCV stitching failed with status: {status}")
        return None
    
    def manual_stitch_fallback(self, image_paths: List[str]) -> np.ndarray:
        """
        Fallback manual stitching using corrected equirectangular projection.
        Used only if OpenCV stitcher fails.
        
        FIXED BUGS:
        - Bug 1: eq_y formula now uses π instead of π/2
        - Bug 3: Removed double weight division
        - Bug 5: Rotation order corrected to R_roll @ R_pitch @ R_yaw
        - Bug 6: Uses inverse mapping instead of forward mapping
        """
        logger.info("Using manual fallback stitching with corrected projection...")
        
        canvas_w, canvas_h = self.output_size
        canvas = np.zeros((canvas_h, canvas_w, 3), dtype=np.float32)
        weights = np.zeros((canvas_h, canvas_w), dtype=np.float32)
        
        num_images = len(image_paths)
        
        for idx, path in enumerate(image_paths):
            img = cv2.imread(path)
            if img is None:
                continue
            
            h, w = img.shape[:2]
            
            # Get orientation from EXIF or estimate from sequence
            orientation = self.extract_orientation_from_exif(path)
            if orientation['yaw'] == 0.0 and num_images > 1:
                orientation['yaw'] = (360.0 / num_images) * idx
            
            yaw = orientation['yaw']
            pitch = orientation['pitch']
            roll = orientation['roll']
            fov = orientation['fov']
            
            logger.info(f"Projecting image {idx}: yaw={yaw:.1f}°, pitch={pitch:.1f}°, roll={roll:.1f}°")
            
            # Create INVERSE rotation matrix (Bug 5 fix: correct order)
            R = self._create_rotation_matrix(yaw, pitch, roll)
            R_inv = R.T  # Inverse of rotation matrix is its transpose
            
            # Focal length from FOV
            focal = w / (2 * np.tan(np.radians(fov / 2)))
            
            # INVERSE MAPPING: iterate over output pixels (Bug 6 fix)
            # For each output pixel, find corresponding input pixel
            for out_y in range(canvas_h):
                for out_x in range(canvas_w):
                    # Convert equirectangular coords to spherical (theta, phi)
                    # Bug 1 fix: correct formula for phi using π
                    theta = (out_x / canvas_w) * 2 * np.pi - np.pi  # [-π, π]
                    phi = (0.5 - out_y / canvas_h) * np.pi  # [π/2, -π/2]
                    
                    # Convert spherical to 3D ray direction
                    ray_world = np.array([
                        np.cos(phi) * np.sin(theta),
                        np.sin(phi),
                        np.cos(phi) * np.cos(theta)
                    ])
                    
                    # Transform to image-local space using inverse rotation
                    ray_local = R_inv @ ray_world
                    
                    # Check if ray points forward (z > 0)
                    if ray_local[2] <= 0:
                        continue
                    
                    # Project to image plane
                    img_x = focal * ray_local[0] / ray_local[2] + w / 2
                    img_y = focal * ray_local[1] / ray_local[2] + h / 2
                    
                    # Check bounds
                    if 0 <= img_x < w - 1 and 0 <= img_y < h - 1:
                        # Bilinear interpolation
                        x0, y0 = int(img_x), int(img_y)
                        x1, y1 = x0 + 1, y0 + 1
                        fx, fy = img_x - x0, img_y - y0
                        
                        pixel = (
                            img[y0, x0] * (1 - fx) * (1 - fy) +
                            img[y0, x1] * fx * (1 - fy) +
                            img[y1, x0] * (1 - fx) * fy +
                            img[y1, x1] * fx * fy
                        )
                        
                        # Weight based on distance from image center (feathering)
                        dist_from_center = np.sqrt(
                            ((img_x - w/2) / (w/2))**2 + 
                            ((img_y - h/2) / (h/2))**2
                        )
                        weight = max(0, 1 - dist_from_center)
                        
                        # Bug 3 fix: accumulate weighted sum, divide once at end
                        canvas[out_y, out_x] += pixel * weight
                        weights[out_y, out_x] += weight
        
        # Single normalization at the end (Bug 3 fix: no double division)
        mask = weights > 0
        canvas[mask] = canvas[mask] / weights[mask, np.newaxis]
        
        # Fill any remaining gaps
        gaps = ~mask
        if np.any(gaps):
            gaps_uint8 = gaps.astype(np.uint8) * 255
            canvas = cv2.inpaint(
                canvas.astype(np.uint8),
                gaps_uint8,
                inpaintRadius=5,
                flags=cv2.INPAINT_TELEA
            )
        
        return canvas.astype(np.uint8)
    
    def _create_rotation_matrix(self, yaw: float, pitch: float, roll: float) -> np.ndarray:
        """
        Create 3D rotation matrix from Euler angles.
        Bug 5 fix: Correct rotation order R_roll @ R_pitch @ R_yaw
        """
        yaw_rad = np.radians(yaw)
        pitch_rad = np.radians(pitch)
        roll_rad = np.radians(roll)
        
        R_yaw = np.array([
            [np.cos(yaw_rad), 0, np.sin(yaw_rad)],
            [0, 1, 0],
            [-np.sin(yaw_rad), 0, np.cos(yaw_rad)]
        ])
        
        R_pitch = np.array([
            [1, 0, 0],
            [0, np.cos(pitch_rad), -np.sin(pitch_rad)],
            [0, np.sin(pitch_rad), np.cos(pitch_rad)]
        ])
        
        R_roll = np.array([
            [np.cos(roll_rad), -np.sin(roll_rad), 0],
            [np.sin(roll_rad), np.cos(roll_rad), 0],
            [0, 0, 1]
        ])
        
        # Bug 5 fix: Correct intrinsic rotation order
        return R_roll @ R_pitch @ R_yaw
    
    def convert_to_equirectangular(self, panorama: np.ndarray) -> np.ndarray:
        """
        Ensure output is proper 2:1 equirectangular format
        """
        h, w = panorama.shape[:2]
        target_w, target_h = self.output_size
        
        # Check if already correct aspect ratio (2:1)
        if abs(w / h - 2.0) < 0.1:
            if w != target_w or h != target_h:
                panorama = cv2.resize(panorama, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4)
            return panorama
        
        # Need to pad/crop to 2:1 aspect ratio
        if w / h > 2.0:
            # Too wide, crop sides
            new_w = int(h * 2)
            offset = (w - new_w) // 2
            panorama = panorama[:, offset:offset + new_w]
        else:
            # Too tall, pad top/bottom with black or mirror
            new_h = w // 2
            pad_total = new_h - h
            pad_top = pad_total // 2
            pad_bottom = pad_total - pad_top
            panorama = cv2.copyMakeBorder(
                panorama, pad_top, pad_bottom, 0, 0,
                cv2.BORDER_REFLECT_101
            )
        
        # Resize to target dimensions
        panorama = cv2.resize(panorama, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4)
        
        return panorama
    
    def process_images(self, image_paths: List[str], output_path: str) -> str:
        """
        Main processing pipeline using OpenCV Stitcher with fallback
        """
        logger.info(f"Processing {len(image_paths)} images for panorama creation")
        
        # Sort images by yaw angle for better stitching
        sorted_paths = self.sort_images_by_yaw(image_paths)
        
        # Try OpenCV stitcher first (handles parallax, seams, blending)
        panorama = self.stitch_with_opencv(sorted_paths)
        
        if panorama is None:
            logger.warning("OpenCV stitcher failed, using manual fallback...")
            panorama = self.manual_stitch_fallback(sorted_paths)
        
        # Convert to proper equirectangular format
        panorama = self.convert_to_equirectangular(panorama)
        
        # Save result
        cv2.imwrite(output_path, panorama, [cv2.IMWRITE_JPEG_QUALITY, 95])
        logger.info(f"Saved panorama to {output_path} ({panorama.shape[1]}x{panorama.shape[0]})")
        
        return output_path


def create_ballr_panorama(image_paths: List[str], session_id: str, output_folder: str = 'output') -> str:
    """
    Main entry point for panorama creation
    """
    os.makedirs(output_folder, exist_ok=True)
    output_path = os.path.join(output_folder, f'ballr_panorama_{session_id}.jpg')
    
    positioner = BallerPositioner()
    result = positioner.process_images(image_paths, output_path)
    
    return result
