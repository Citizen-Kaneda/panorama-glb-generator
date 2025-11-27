# Panorama GLB Generator

A Flask-based web application that processes multiple overlapping images to create 360° panoramic experiences. Transforms 6-64 high-resolution JPEG/PNG images into interactive GLB files with panoramic texture mapping.

## Features

- **Large Dataset Support**: 6-64 images, up to 500MB total
- **High-Resolution Processing**: 1920x1080 image processing
- **Batch Stitching**: Intelligent processing for large image sets
- **Interactive 3D Viewer**: Model-viewer with advanced camera controls
- **Professional Output**: GLB files + JPEG panoramas

## Quick Start

1. **Install dependencies:**
```bash
pip install -r install_requirements.txt
```

2. **Set environment variables:**
```bash
export SESSION_SECRET="your-secret-key"
export DATABASE_URL="sqlite:///panorama.db"
```

3. **Run application:**
```bash
python main.py
```

## Production Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for complete setup instructions.

## System Requirements

- Python 3.8+
- 8GB+ RAM (recommended for large datasets)
- OpenCV dependencies
- 500MB+ disk space

## Architecture

- **Flask Backend**: Image processing and 3D model generation
- **OpenCV Stitching**: Advanced panorama creation with batch processing
- **Interactive Frontend**: Bootstrap UI with 3D model viewer
- **Optimized Pipeline**: Memory-efficient processing for professional workflows

## Recent Updates

- Expanded upload capacity to 500MB
- Increased image limit to 64 files
- Implemented batch stitching for large datasets
- Added fallback processing for OpenCV limitations
- Optimized for professional photography workflows