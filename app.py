#!/usr/bin/env python3
"""
CUT Pavers Panorama 360° Viewer
Copyright © 2025 LAYTON MALONEY
1056 QUADLING Ave, Coquitlam BC V3K2B2
CUT Pavers - Canada Corporation 17468245
Tyler Wallus Creations - Pacific Northwest Outdoor Surfaces
Patent Pending. All Rights Reserved.
Date: November 21, 2025

Panorama stitching based on lukasalexanderweber/stitching library
================================================================================
"""
import sys
import os

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Auto-install critical dependencies
try:
    import flask
except ImportError:
    print("Installing Flask...")
    os.system("pip3 install --user flask")
    import flask

try:
    import cv2
except ImportError:
    print("Installing OpenCV...")
    os.system("pip3 install --user opencv-python")

import logging
import uuid
import shutil
from flask import Flask, request, render_template, redirect, url_for, flash, send_file, jsonify
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
import threading
import time

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key-change-in-production")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# Configuration
UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'output'
TILE_TEXTURES_FOLDER = 'tile_textures'
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png'}
MAX_CONTENT_LENGTH = 500 * 1024 * 1024  # 500MB max file size

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER
app.config['TILE_TEXTURES_FOLDER'] = TILE_TEXTURES_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# Database configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL')
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize database
from models import db
db.init_app(app)

# Create database tables
with app.app_context():
    db.create_all()

# Register API blueprints
from api import register_blueprints
register_blueprints(app)

# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)
os.makedirs(os.path.join(OUTPUT_FOLDER, 'static_photosphere'), exist_ok=True)

# Global processing status storage
processing_status = {}

# Auto-initialize panorama GLB at startup
def initialize_panorama_glb():
    """Generate panorama GLB from stitched image at startup"""
    try:
        stitched_pano = os.path.join(UPLOAD_FOLDER, 'stitched_panorama.jpg')
        glb_output = os.path.join(OUTPUT_FOLDER, 'static_photosphere', 'panorama_static_p.glb')
        
        # Check if GLB already exists and is recent
        if os.path.exists(glb_output):
            glb_age = time.time() - os.path.getmtime(glb_output)
            if glb_age < 3600:  # Less than 1 hour old
                logger.info("✓ GLB file is current, skipping regeneration")
                return
        
        # Stitch panorama if needed
        if not os.path.exists(stitched_pano):
            logger.info("Stitching panorama from source images...")
            os.system(f"python3 stitch_panorama.py static/Photosphere {stitched_pano}")
        
        # Generate GLB
        if os.path.exists(stitched_pano):
            logger.info("Generating GLB from panorama...")
            from glb_generator import GLBGenerator
            gen = GLBGenerator()
            gen.create_panoramic_glb(stitched_pano, 'static_photosphere')
            logger.info("✓ Panorama GLB ready")
            
            # Queue high-res version in background
            def generate_highres():
                try:
                    logger.info("Generating high-res version in background...")
                    gen.create_high_res_glb(stitched_pano, 'static_photosphere_hires')
                    logger.info("✓ High-res panorama ready for download")
                except Exception as e:
                    logger.warning(f"High-res generation failed: {e}")
            
            if not os.path.exists(os.path.join(OUTPUT_FOLDER, 'static_photosphere_hires')):
                threading.Thread(target=generate_highres, daemon=True).start()
    except Exception as e:
        logger.error(f"Panorama initialization failed: {e}")

# Initialize on startup
initialize_panorama_glb()

# Add intersection API routes
try:
    from app_intersections import add_intersection_routes
    add_intersection_routes(app)
except ImportError:
    logger.warning("Could not import intersection routes")

def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def process_panorama_task(session_id, image_paths, use_patch_mode=False):
    """Background task for processing panorama"""
    try:
        processing_status[session_id] = {
            'status': 'processing',
            'stage': 'stitching',
            'progress': 0,
            'message': 'Starting image processing...'
        }
        
        logger.info(f"Starting processing for session {session_id} with {len(image_paths)} images (patch_mode={use_patch_mode})")
        logger.info(f"Image paths: {image_paths}")
        
        # LAZY IMPORT - Only import heavy libraries when needed
        logger.info("Importing PanoramaProcessor...")
        from panorama_processor import PanoramaProcessor
        logger.info("Importing GLBGenerator...")
        from glb_generator import GLBGenerator
        
        # Initialize processors
        logger.info("Initializing processors...")
        panorama_processor = PanoramaProcessor()
        glb_generator = GLBGenerator()
        
        # Use patch mode for testing geometry (single image on sphere)
        if use_patch_mode:
            logger.info("Using patch mode - creating single-image patch panorama")
            processing_status[session_id].update({
                'stage': 'patching',
                'progress': 30,
                'message': 'Creating single-image patch panorama...'
            })
            panorama_path = panorama_processor.create_single_image_patch_panorama(image_paths, session_id, num_images=len(image_paths))
        else:
            # Stage 1: Fast downscaling
            processing_status[session_id].update({
                'stage': 'downscaling',
                'progress': 20,
                'message': f'Fast downscaling {len(image_paths)} images...'
            })
            
            # Downscale images to memory arrays (5x faster than PIL)
            image_arrays = panorama_processor.downscale_images(image_paths)
            
            # Stage 2: Ballr positioning using EXIF orientation data
            processing_status[session_id].update({
                'stage': 'positioning',
                'progress': 50,
                'message': 'Positioning images using EXIF orientation data...'
            })
            
            # Pass image paths and processing_status for live progress updates during pairwise stitching
            panorama_path = panorama_processor.stitch_panorama(image_arrays, session_id, image_paths=image_paths, processing_status=processing_status[session_id])
        
        # Stage 2: Generate GLB (panorama already created)
        processing_status[session_id].update({
            'stage': 'generating_glb',
            'progress': 70,
            'message': 'Generating 3D GLB file...'
        })
        
        glb_path = glb_generator.create_panoramic_glb(panorama_path, session_id)
        
        # Stage 4: Complete
        processing_status[session_id].update({
            'status': 'completed',
            'stage': 'complete',
            'progress': 100,
            'message': 'Processing complete!',
            'glb_path': glb_path,
            'panorama_path': panorama_path
        })
        
        # No temporary files to cleanup (optimized processor works in memory)
                
        logger.info(f"Processing completed for session {session_id}")
        
    except Exception as e:
        logger.error(f"Error processing panorama for session {session_id}: {str(e)}")
        processing_status[session_id] = {
            'status': 'error',
            'stage': 'error',
            'progress': 0,
            'message': f'Error: {str(e)}'
        }

@app.route('/')
def index():
    """Home page - redirect to test GLB viewer"""
    return redirect(url_for('test_glb'))

@app.route('/upload', methods=['GET', 'POST'])
def upload_page():
    """Combined upload and viewer page"""
    if request.method == 'GET':
        return render_template('index.html')
    
    # Handle POST - process uploaded images and return JSON
    try:
        # Check if files were uploaded
        if 'images' not in request.files:
            return jsonify({'error': 'No files selected'}), 400
        
        files = request.files.getlist('images')
        
        # Validate file count
        if len(files) < 6 or len(files) > 64:
            return jsonify({'error': 'Please upload between 6 and 64 images'}), 400
        
        # Generate session ID
        session_id = str(uuid.uuid4())
        session_folder = os.path.join(UPLOAD_FOLDER, session_id)
        os.makedirs(session_folder, exist_ok=True)
        
        # Initialize processing status immediately so frontend polling works
        processing_status[session_id] = {
            'status': 'uploading',
            'stage': 'upload',
            'progress': 0,
            'message': 'Saving uploaded files...'
        }
        
        # Save uploaded files
        image_paths = []
        for i, file in enumerate(files):
            if file and file.filename and allowed_file(file.filename):
                filename = secure_filename(f"image_{i}_{file.filename}")
                file_path = os.path.join(session_folder, filename)
                file.save(file_path)
                image_paths.append(file_path)
            else:
                shutil.rmtree(session_folder)  # Cleanup
                processing_status.pop(session_id, None)  # Remove status entry
                return jsonify({'error': f'Invalid file: {file.filename}'}), 400
        
        # Update status before starting processing
        processing_status[session_id]['status'] = 'queued'
        processing_status[session_id]['message'] = f'Ready to process {len(image_paths)} images'
        
        # Start background processing
        processing_thread = threading.Thread(
            target=process_panorama_task, 
            args=(session_id, image_paths)
        )
        processing_thread.daemon = True
        processing_thread.start()
        
        # Return JSON with session_id for frontend polling
        return jsonify({'session_id': session_id, 'message': 'Processing started'})
        
    except Exception as e:
        logger.error(f"Error in upload: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/process', methods=['POST'])
def process_images():
    """Handle image upload and start processing"""
    try:
        # Check if files were uploaded
        if 'images' not in request.files:
            flash('No files selected', 'error')
            return redirect(url_for('upload_page'))
        
        files = request.files.getlist('images')
        
        # Validate file count
        if len(files) < 6 or len(files) > 64:
            flash('Please upload between 6 and 64 images', 'error')
            return redirect(url_for('upload_page'))
        
        # Generate session ID
        session_id = str(uuid.uuid4())
        session_folder = os.path.join(UPLOAD_FOLDER, session_id)
        os.makedirs(session_folder, exist_ok=True)
        
        # Save uploaded files
        image_paths = []
        for i, file in enumerate(files):
            if file and file.filename and allowed_file(file.filename):
                filename = secure_filename(f"image_{i}_{file.filename}")
                file_path = os.path.join(session_folder, filename)
                file.save(file_path)
                image_paths.append(file_path)
            else:
                flash(f'Invalid file: {file.filename}', 'error')
                shutil.rmtree(session_folder)  # Cleanup
                return redirect(url_for('upload_page'))
        
        # Start background processing
        processing_thread = threading.Thread(
            target=process_panorama_task, 
            args=(session_id, image_paths)
        )
        processing_thread.daemon = True
        processing_thread.start()
        
        # Redirect to processing page
        return redirect(url_for('processing_page', session_id=session_id))
        
    except Exception as e:
        logger.error(f"Error in process_images: {str(e)}")
        flash(f'Error processing images: {str(e)}', 'error')
        return redirect(url_for('upload_page'))

@app.route('/processing/<session_id>')
def processing_page(session_id):
    """Processing status page - redirect to main page"""
    return redirect(url_for('upload_page'))

@app.route('/create-session', methods=['POST'])
def create_session():
    """Create a new upload session for sequential uploads"""
    session_id = str(uuid.uuid4())
    session_dir = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
    os.makedirs(session_dir, exist_ok=True)
    
    processing_status[session_id] = {
        'status': 'created',
        'files': [],
        'total': 0
    }
    
    logger.info(f"Created session: {session_id}")
    return jsonify({'session_id': session_id})

@app.route('/upload-single', methods=['POST'])
def upload_single():
    """Handle single file upload for sequential processing"""
    try:
        session_id = request.form.get('session_id')
        file_index = request.form.get('index')
        total_files = request.form.get('total')
        
        logger.info(f"Upload attempt: session={session_id}, file={file_index}/{total_files}")
        
        if 'file' not in request.files:
            logger.error("No file in request")
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            logger.error("Empty filename")
            return jsonify({'error': 'No file selected'}), 400
        
        # Check file size
        file.seek(0, 2)  # Seek to end
        file_size = file.tell()
        file.seek(0)  # Reset to beginning
        
        logger.info(f"File size: {file_size} bytes for {file.filename}")
        
        if file_size > 50 * 1024 * 1024:  # 50MB per file limit
            logger.error(f"File too large: {file_size} bytes")
            return jsonify({'error': 'File too large (max 50MB per file)'}), 400
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Add index to filename to maintain order
            filename = f"{int(file_index):03d}_{filename}"
            
            session_dir = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
            os.makedirs(session_dir, exist_ok=True)
            
            file_path = os.path.join(session_dir, filename)
            
            # Save with error handling
            try:
                file.save(file_path)
                logger.info(f"Successfully saved: {file_path}")
            except Exception as save_error:
                logger.error(f"Failed to save file: {save_error}")
                return jsonify({'error': f'Failed to save file: {str(save_error)}'}), 500
            
            # Verify file was saved
            if not os.path.exists(file_path):
                logger.error(f"File not found after save: {file_path}")
                return jsonify({'error': 'File save verification failed'}), 500
            
            # Update session status
            if session_id in processing_status:
                processing_status[session_id]['files'].append(file_path)
                processing_status[session_id]['total'] = int(total_files)
            else:
                logger.warning(f"Session {session_id} not found in processing_status")
            
            logger.info(f"Successfully uploaded file {file_index}/{total_files}: {filename} to session {session_id}")
            
            return jsonify({'status': 'success', 'filename': filename, 'size': file_size})
        
        logger.error(f"Invalid file type: {file.filename}")
        return jsonify({'error': 'Invalid file type'}), 400
        
    except Exception as e:
        logger.error(f"Upload error for session {session_id}, file {file_index}: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/process/<session_id>')
def process_session(session_id):
    """Process uploaded files for a session"""
    try:
        session_dir = os.path.join(app.config['UPLOAD_FOLDER'], session_id)
        
        if not os.path.exists(session_dir):
            flash('Session not found', 'error')
            return redirect(url_for('upload_page'))
        
        # Get all uploaded files
        image_paths = []
        for filename in sorted(os.listdir(session_dir)):
            if allowed_file(filename):
                image_paths.append(os.path.join(session_dir, filename))
        
        if len(image_paths) < 6:
            flash('Not enough images uploaded', 'error')
            return redirect(url_for('upload_page'))
        
        logger.info(f"Starting processing for session {session_id} with {len(image_paths)} images")
        
        # Start processing in background
        thread = threading.Thread(
            target=process_panorama_task,
            args=(session_id, image_paths)
        )
        thread.daemon = True
        thread.start()
        
        # Redirect to processing page
        return redirect(url_for('processing_page', session_id=session_id))
        
    except Exception as e:
        logger.error(f"Process error: {str(e)}")
        flash('Processing failed', 'error')
        return redirect(url_for('upload_page'))

@app.route('/status/<session_id>')
def get_status(session_id):
    """Get processing status as JSON"""
    # Check if session exists in memory
    if session_id in processing_status:
        status = processing_status[session_id]
    else:
        # Session not in memory - check if files exist on disk
        glb_path = os.path.join(OUTPUT_FOLDER, session_id, f"panorama_{session_id[:8]}.glb")
        panorama_path = os.path.join(UPLOAD_FOLDER, session_id, "stitched_panorama.png")
        
        if os.path.exists(glb_path) and os.path.exists(panorama_path):
            # Files exist - return completed status
            status = {
                'status': 'completed',
                'stage': 'completed',
                'progress': 100,
                'message': 'Processing complete',
                'glb_path': glb_path,
                'panorama_path': panorama_path
            }
        else:
            # No files, no session - truly not found
            status = {
                'status': 'not_found',
                'stage': 'error',
                'progress': 0,
                'message': 'Session not found',
                'error': 'Session not found'
            }
    
    # Add glb_url if processing is completed
    if status.get('status') == 'completed' and (status.get('glb_path') or os.path.exists(os.path.join(OUTPUT_FOLDER, session_id, f"panorama_{session_id[:8]}.glb"))):
        status['glb_url'] = f'/glb_viewer/{session_id}'
    
    # Add error field for frontend
    if status.get('status') == 'error' and 'error' not in status:
        status['error'] = status.get('message', 'Unknown error')
    
    return jsonify(status)

@app.route('/download/<session_id>')
def download_glb(session_id):
    """Download the generated GLB file"""
    try:
        status = processing_status.get(session_id)
        if not status or status.get('status') != 'completed':
            flash('File not ready for download', 'error')
            return redirect(url_for('index'))
        
        glb_path = status.get('glb_path')
        if not glb_path or not os.path.exists(glb_path):
            flash('GLB file not found', 'error')
            return redirect(url_for('index'))
        
        return send_file(
            glb_path,
            as_attachment=True,
            download_name=f'panorama_{session_id[:8]}.glb',
            mimetype='model/gltf-binary'
        )
        
    except Exception as e:
        logger.error(f"Error downloading GLB for session {session_id}: {str(e)}")
        flash(f'Error downloading file: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/download_panorama/<session_id>')
def download_panorama(session_id):
    """Download the stitched panorama image"""
    try:
        status = processing_status.get(session_id)
        if not status or status.get('status') != 'completed':
            flash('File not ready for download', 'error')
            return redirect(url_for('index'))
        
        panorama_path = status.get('panorama_path')
        if not panorama_path or not os.path.exists(panorama_path):
            flash('Panorama file not found', 'error')
            return redirect(url_for('index'))
        
        return send_file(
            panorama_path,
            as_attachment=True,
            download_name=f'panorama_{session_id[:8]}.png',
            mimetype='image/png'
        )
        
    except Exception as e:
        logger.error(f"Error downloading panorama for session {session_id}: {str(e)}")
        flash(f'Error downloading file: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/download_direct/<session_id>')
def download_direct_page(session_id):
    """Direct download page for completed files"""
    # Check if files exist
    session_folder = os.path.join(UPLOAD_FOLDER, session_id)
    output_folder = os.path.join(OUTPUT_FOLDER, session_id)
    
    panorama_path = os.path.join(session_folder, "stitched_panorama.png")
    glb_path = os.path.join(output_folder, f"panorama_{session_id[:8]}.glb")
    
    if not (os.path.exists(panorama_path) and os.path.exists(glb_path)):
        flash('Files not found for this session', 'error')
        return redirect(url_for('index'))
    
    return redirect(url_for('upload_page'))

@app.route('/download_glb_direct/<session_id>')
def download_glb_direct(session_id):
    """Direct GLB download without status check"""
    try:
        glb_path = os.path.join(OUTPUT_FOLDER, session_id, f"panorama_{session_id[:8]}.glb")
        if not os.path.exists(glb_path):
            flash('GLB file not found', 'error')
            return redirect(url_for('index'))
        
        return send_file(
            glb_path,
            as_attachment=True,
            download_name=f'panorama_{session_id[:8]}.glb',
            mimetype='model/gltf-binary'
        )
        
    except Exception as e:
        logger.error(f"Error downloading GLB directly for session {session_id}: {str(e)}")
        flash(f'Error downloading file: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/download_panorama_direct/<session_id>')
def download_panorama_direct(session_id):
    """Direct panorama download without status check"""
    try:
        panorama_path = os.path.join(UPLOAD_FOLDER, session_id, "stitched_panorama.png")
        if not os.path.exists(panorama_path):
            flash('Panorama file not found', 'error')
            return redirect(url_for('index'))
        
        return send_file(
            panorama_path,
            as_attachment=True,
            download_name=f'panorama_{session_id[:8]}.png',
            mimetype='image/png'
        )
        
    except Exception as e:
        logger.error(f"Error downloading panorama directly for session {session_id}: {str(e)}")
        flash(f'Error downloading file: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/preview_panorama/<session_id>')
def preview_panorama(session_id):
    """Serve panorama image for preview (not download)"""
    try:
        panorama_path = os.path.join(UPLOAD_FOLDER, session_id, "stitched_panorama.png")
        if not os.path.exists(panorama_path):
            return "Image not found", 404
        
        return send_file(
            panorama_path,
            mimetype='image/png'
        )
        
    except Exception as e:
        logger.error(f"Error serving panorama preview for session {session_id}: {str(e)}")
        return "Error loading image", 500

@app.route('/glb_viewer/<session_id>')
@app.route('/glb_viewer/<session_id>/intermediate')
def glb_viewer(session_id):
    """Serve GLB file for 3D viewer (not download) - serves intermediate or final GLB"""
    try:
        # Check if intermediate GLB exists (during live stitching)
        intermediate_glb = os.path.join(OUTPUT_FOLDER, session_id, f"panorama_{session_id[:8]}.glb")
        final_glb = os.path.join(OUTPUT_FOLDER, session_id, f"panorama_{session_id[:8]}.glb")
        
        # Serve intermediate if it exists and is being updated, otherwise final
        if os.path.exists(intermediate_glb):
            glb_path = intermediate_glb
        elif os.path.exists(final_glb):
            glb_path = final_glb
        else:
            return "GLB file not found", 404
        
        return send_file(
            glb_path,
            mimetype='model/gltf-binary'
        )
        
    except Exception as e:
        logger.error(f"Error serving GLB for viewer for session {session_id}: {str(e)}")
        return "Error loading GLB file", 500

@app.route('/test_glb')
def test_glb():
    """Simple test viewer for debugging GLB rendering"""
    return render_template('test_glb.html')

@app.errorhandler(413)
def too_large(e):
    flash('File too large. Maximum size is 500MB total.', 'error')
    return redirect(url_for('upload_page'))

@app.route('/process_static_images')
def process_static_images():
    """Process static Photosphere images and redirect to viewer"""
    import glob
    
    session_id = "static_photosphere"
    
    # Check if already processed
    glb_path = os.path.join(OUTPUT_FOLDER, session_id, f"panorama_{session_id[:8]}.glb")
    if os.path.exists(glb_path):
        logger.info(f"GLB already exists: {glb_path}")
        return redirect(url_for('view_static'))
    
    # Get all images
    image_paths = sorted(glob.glob("static/Photosphere/*.jpeg"))
    if len(image_paths) < 6:
        return f"Error: Need at least 6 images, found {len(image_paths)}", 400
    
    logger.info(f"Processing {len(image_paths)} static images")
    
    # Initialize processing status
    processing_status[session_id] = {
        'status': 'processing',
        'stage': 'initializing',
        'progress': 0,
        'message': f'Processing {len(image_paths)} images...'
    }
    
    # Start background processing with PATCH MODE enabled for testing
    processing_thread = threading.Thread(
        target=process_panorama_task,
        args=(session_id, image_paths, True)
    )
    processing_thread.daemon = True
    processing_thread.start()
    
    # Redirect to viewer which will poll for completion
    return redirect(url_for('view_static'))

@app.route('/view/static')
def view_static():
    """View the static photosphere panorama"""
    return render_template('viewer.html', session_id='static_photosphere')

@app.route('/test')
def test_page():
    """Simplified test page to verify deployment"""
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Panorama Generator - Test Page</title>
        <style>
            body { 
                font-family: Arial, sans-serif; 
                max-width: 800px; 
                margin: 50px auto; 
                padding: 20px;
                background: #1a1a1a;
                color: #fff;
            }
            h1 { color: #4CAF50; }
            .status { 
                background: #2d2d2d; 
                padding: 20px; 
                border-radius: 8px; 
                margin: 20px 0;
            }
            .success { color: #4CAF50; }
            form {
                background: #2d2d2d;
                padding: 20px;
                border-radius: 8px;
                margin: 20px 0;
            }
            input[type="file"] {
                margin: 10px 0;
                padding: 10px;
                background: #3d3d3d;
                color: #fff;
                border: 1px solid #555;
                border-radius: 4px;
                width: 100%;
            }
            button {
                background: #4CAF50;
                color: white;
                padding: 12px 24px;
                border: none;
                border-radius: 4px;
                cursor: pointer;
                font-size: 16px;
                margin-top: 10px;
            }
            button:hover { background: #45a049; }
        </style>
    </head>
    <body>
        <h1>✅ Panorama Generator - Deployment Test</h1>
        
        <div class="status">
            <h2 class="success">Status: Server Running</h2>
            <p>This simplified test page loaded successfully!</p>
            <p>Server is responding correctly at: ''' + request.host + '''</p>
        </div>
        
        <div class="status">
            <h3>Quick Upload Test</h3>
            <form action="/process" method="POST" enctype="multipart/form-data">
                <label>Upload 6-64 images (JPG/PNG):</label>
                <input type="file" name="images" multiple accept=".jpg,.jpeg,.png" required>
                <button type="submit">Process Panorama</button>
            </form>
        </div>
        
        <div class="status">
            <h3>Next Steps:</h3>
            <p>✓ Server deployment successful</p>
            <p>✓ Basic routing works</p>
            <p>→ Main page available at: <a href="/" style="color: #4CAF50;">http://''' + request.host + '''/</a></p>
        </div>
    </body>
    </html>
    '''

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
