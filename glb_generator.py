"""
Panorama GLB Generator with UV Mapping and Color Correction

Panorama 360° Viewer Application
Copyright © 2025 LAYTON MALONEY
1056 QUADLING Ave, Coquitlam BC V3K2B2
Trade Name: CUT Pavers - Canada Corporation 17468245
Tyler Wallus Creations - Pacific Northwest Outdoor Surfaces
Patent Pending. All Rights Reserved.

Date: November 21, 2025

Panorama stitching based on lukasalexanderweber/stitching library
Original stitching pipeline: https://github.com/lukasalexanderweber/stitching

Converts equirectangular panorama images to high-definition GLB files
with proper UV mapping for robust texture display.
"""

import numpy as np
import os
import logging
from PIL import Image
import trimesh
from trimesh.visual import TextureVisuals

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

COPYRIGHT_NOTICE = """
================================================================================
Panorama 360° Viewer
Copyright © 2025 LAYTON MALONEY
1056 QUADLING Ave, Coquitlam BC V3K2B2
CUT Pavers - Canada Corporation 17468245
Tyler Wallus Creations - Pacific Northwest Outdoor Surfaces
Patent Pending. All Rights Reserved.
Date: November 21, 2025
================================================================================
"""

class GeodesicPanoramaGenerator:
    """Generate high-definition GLB files from equirectangular panoramas with UV mapping"""
    
    def __init__(self):
        logger.info(COPYRIGHT_NOTICE)
    
    def create_geodesic_glb(self, panorama_path, session_id, texture_size=4000, subdivisions=6):
        """
        Create high-definition GLB from equirectangular panorama using UV mapping
        
        Args:
            panorama_path: Path to equirectangular panorama image
            session_id: Session ID for output naming
            texture_size: Width of panorama texture to use (height = texture_size/2)
            subdivisions: Icosphere subdivision level
            
        Returns:
            Path to generated GLB file
        """
        try:
            logger.info(f"Creating panorama GLB from {panorama_path}")
            logger.info(f"Texture size: {texture_size}x{texture_size//2}, Subdivisions: {subdivisions}")
            
            # Load panorama
            pano_img = Image.open(panorama_path)
            pano_img = pano_img.resize((texture_size, texture_size // 2), Image.Resampling.LANCZOS)
            pano_array = np.array(pano_img)
            pano_h, pano_w = pano_array.shape[:2]
            
            logger.info(f"Loaded panorama: {pano_w}x{pano_h}")
            
            # Create icosphere (geodesic)
            sphere = trimesh.creation.icosphere(subdivisions=subdivisions, radius=1.0)
            logger.info(f"Created icosphere: {len(sphere.vertices)} vertices, {len(sphere.faces)} faces")
            
            # Flip faces for interior viewing
            sphere.faces = np.fliplr(sphere.faces)
            
            # Generate UV coordinates
            logger.info(f"Generating UV coordinates...")
            vertices = sphere.vertices
            uv_coords = np.zeros((len(vertices), 2), dtype=np.float32)
            
            for i, vertex in enumerate(vertices):
                # Normalize to unit sphere
                v_norm = vertex / np.linalg.norm(vertex)
                x, y, z = v_norm[0], v_norm[1], v_norm[2]
                
                # Convert to spherical coordinates (equirectangular projection)
                theta = np.arctan2(x, z)
                phi = np.arcsin(np.clip(y, -1, 1))
                
                # Map to UV coordinates [0, 1]
                u = (theta + np.pi) / (2 * np.pi)
                v = (np.pi/2 - phi) / np.pi
                v = 1.0 - v  # Flip V for correct orientation
                
                uv_coords[i] = [u, v]
            
            logger.info(f"Generated UV coordinates for {len(vertices)} vertices")
            
            # Assign UV coordinates and texture
            sphere.visual = TextureVisuals(
                uv=uv_coords,
                image=Image.fromarray(pano_array.astype(np.uint8))
            )
            
            # Export to GLB
            output_dir = os.path.join('output', session_id)
            os.makedirs(output_dir, exist_ok=True)
            glb_path = os.path.join(output_dir, f'panorama_{session_id[:8]}.glb')
            
            sphere.export(glb_path, include_normals=True)
            
            file_size = os.path.getsize(glb_path)
            logger.info(f"✓ GLB created: {glb_path}")
            logger.info(f"  File size: {file_size / 1024 / 1024:.1f}MB")
            logger.info(f"  Vertices: {len(vertices)}")
            logger.info(f"  Faces: {len(sphere.faces)}")
            logger.info(f"  Texture: {pano_w}x{pano_h}")
            
            return glb_path
            
        except Exception as e:
            logger.error(f"Error creating panorama GLB: {str(e)}", exc_info=True)
            raise

# Maintain backward compatibility
class GLBGenerator(GeodesicPanoramaGenerator):
    """Backward compatible interface"""
    
    def create_panoramic_glb(self, panorama_path, session_id):
        """Viewer version - high quality with UV mapping"""
        return self.create_geodesic_glb(panorama_path, session_id, texture_size=4000, subdivisions=6)
    
    def create_high_res_glb(self, panorama_path, session_id):
        """Ultra high resolution version"""
        return self.create_geodesic_glb(panorama_path, session_id, texture_size=8000, subdivisions=6)
