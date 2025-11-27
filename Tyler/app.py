#!/usr/bin/env python3
"""
Tyler - Image Upload Server for Panorama GLB Generator
Receives drone images from Tyler1 client
"""
import os
import sys
import logging
from flask import Flask, request, jsonify
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
import uuid

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# Configuration for 2GB RAM droplet
UPLOAD_FOLDER = os.path.expanduser('~/panorama_uploads')
OUTPUT_FOLDER = os.path.expanduser('~/panorama_output')
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png'}
MAX_CONTENT_LENGTH = 500 * 1024 * 1024  # 500MB

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'service': 'Tyler Image Upload Server'}), 200

@app.route('/api/upload', methods=['POST'])
def upload_images():
    """
    Receive image uploads from Tyler1 client
    Expects: files[] array of images, session_id (optional)
    """
    try:
        session_id = request.form.get('session_id', str(uuid.uuid4()))
        
        # Create session folder
        session_folder = os.path.join(UPLOAD_FOLDER, session_id)
        os.makedirs(session_folder, exist_ok=True)
        
        # Handle multiple file uploads
        uploaded_files = []
        if 'files[]' not in request.files:
            return jsonify({'error': 'No files provided'}), 400
        
        files = request.files.getlist('files[]')
        
        if len(files) == 0:
            return jsonify({'error': 'No files selected'}), 400
        
        for file in files:
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                filepath = os.path.join(session_folder, filename)
                file.save(filepath)
                uploaded_files.append(filename)
                logger.info(f"Uploaded: {filename} to session {session_id}")
        
        if not uploaded_files:
            return jsonify({'error': 'No valid image files uploaded'}), 400
        
        logger.info(f"Session {session_id}: {len(uploaded_files)} images received")
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'uploaded_count': len(uploaded_files),
            'files': uploaded_files,
            'message': f'Received {len(uploaded_files)} images. Ready for stitching.'
        }), 200
        
    except Exception as e:
        logger.error(f"Upload error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/process/<session_id>', methods=['POST'])
def process_panorama(session_id):
    """
    Trigger panorama stitching for uploaded images using spherical positioning (ballr)
    Runs background processing for 2GB RAM optimization
    """
    try:
        session_folder = os.path.join(UPLOAD_FOLDER, session_id)
        
        if not os.path.exists(session_folder):
            return jsonify({'error': 'Session not found'}), 404
        
        # Get list of images (sorted for consistent order)
        images = sorted([f for f in os.listdir(session_folder) if allowed_file(f)])
        
        if len(images) < 2:
            return jsonify({'error': 'Need at least 2 images to create panorama'}), 400
        
        # Get full paths to images
        image_paths = [os.path.join(session_folder, img) for img in images]
        
        logger.info(f"Starting panorama processing for {len(images)} images in session {session_id}")
        
        # Use spherical positioning (ballr) for proper equirectangular projection
        from ballr import create_ballr_panorama
        
        try:
            panorama_path = create_ballr_panorama(image_paths, session_id, OUTPUT_FOLDER)
            logger.info(f"Panorama created successfully: {panorama_path}")
            
            return jsonify({
                'success': True,
                'session_id': session_id,
                'image_count': len(images),
                'status': 'completed',
                'panorama_path': panorama_path,
                'message': f'Successfully processed {len(images)} images into equirectangular panorama'
            }), 200
            
        except Exception as process_error:
            logger.error(f"Panorama processing error: {str(process_error)}")
            return jsonify({
                'success': False,
                'session_id': session_id,
                'error': f'Processing failed: {str(process_error)}',
                'status': 'failed'
            }), 500
        
    except Exception as e:
        logger.error(f"Processing error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/status/<session_id>', methods=['GET'])
def get_status(session_id):
    """Get processing status for a session"""
    try:
        session_folder = os.path.join(UPLOAD_FOLDER, session_id)
        
        if not os.path.exists(session_folder):
            return jsonify({'error': 'Session not found'}), 404
        
        images = [f for f in os.listdir(session_folder) if allowed_file(f)]
        
        return jsonify({
            'session_id': session_id,
            'uploaded_images': len(images),
            'status': 'uploaded'
        }), 200
        
    except Exception as e:
        logger.error(f"Status error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/', methods=['GET'])
def index():
    """Simple status page"""
    return jsonify({
        'service': 'Tyler Image Upload Server',
        'version': '1.0',
        'endpoints': {
            '/health': 'Health check',
            '/api/upload': 'POST - Upload images',
            '/api/process/<session_id>': 'POST - Process panorama',
            '/api/status/<session_id>': 'GET - Check status'
        }
    }), 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=False)
