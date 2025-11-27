# Tyler - Image Upload Server for Panorama GLB Generator

Tyler is the upload server component that receives drone images from the Tyler1 client and prepares them for panorama stitching.

## Architecture

- **Tyler1** (Upload Client) → Sends images via HTTP POST
- **Tyler** (Upload Server) → Receives and stores images, triggers processing
- **Droplet** (Processing Server) → 2GB RAM Premium Intel on DigitalOcean

## Deployment to DigitalOcean Droplet

### Prerequisites
- DigitalOcean droplet: Premium Intel, 2GB RAM (142.93.149.220)
- SSH access with root credentials
- `rsync` installed locally

### Quick Deploy

```bash
# First time full deployment
./deploy.sh

# Update existing deployment
./deploy.sh --sync-only
```

The deploy script will:
1. Sync all files to `/opt/tyler1/tyler/`
2. Install Python dependencies
3. Setup systemd service for auto-restart
4. Configure gunicorn on port 5001 (proxied via nginx on port 80)

### Manual Deployment

```bash
# SSH into droplet
ssh root@142.93.149.220

# Navigate to deployment directory
cd /opt/tyler1/tyler

# Install dependencies
pip3 install -r requirements.txt

# Create upload directories
mkdir -p ~/panorama_uploads ~/panorama_output

# Start server
gunicorn --bind 127.0.0.1:5001 --workers 4 main:app
```

## API Endpoints

### Health Check
```
GET /health
Response: {"status": "healthy", "service": "Tyler Image Upload Server"}
```

### Upload Images
```
POST /api/upload
Parameters:
  - files[]: Array of image files (JPEG/PNG)
  - session_id (optional): Custom session ID

Response:
{
  "success": true,
  "session_id": "uuid",
  "uploaded_count": 35,
  "files": ["image1.jpg", "image2.jpg", ...],
  "message": "Received 35 images. Ready for stitching."
}
```

### Process Panorama
```
POST /api/process/<session_id>
Response:
{
  "success": true,
  "session_id": "uuid",
  "image_count": 35,
  "status": "processing",
  "message": "Processing 35 images for panorama stitching..."
}
```

### Check Status
```
GET /api/status/<session_id>
Response:
{
  "session_id": "uuid",
  "uploaded_images": 35,
  "status": "uploaded"
}
```

## Configuration for 2GB RAM Droplet

The server is optimized for limited memory:
- Gunicorn: 4 workers (conservative for 2GB)
- Timeout: 120 seconds per request
- Upload limit: 500MB per file
- Image caching: Disabled to preserve RAM

## Monitoring

View real-time logs:
```bash
ssh root@142.93.149.220
journalctl -u tyler.service -f
```

Check service status:
```bash
systemctl status tyler
```

## Environment Variables

Required for production:
- `SESSION_SECRET` - Flask session key (set in systemd service)

Optional:
- `FLASK_ENV` - Set to "production" (default)

## Storage

Uploads stored in:
- `/root/panorama_uploads/<session_id>/` - Raw images
- `/root/panorama_output/<session_id>/` - Processed panoramas

## Nginx Proxy Configuration

Tyler runs on port 5001. Nginx proxy (port 80) is configured separately on the droplet:

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:5001;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    client_max_body_size 500M;
}
```

## Development

Local testing:
```bash
export SESSION_SECRET="dev-key"
python3 app.py
curl -F "files[]=@image.jpg" http://localhost:5001/api/upload
```

## License

© 2025 Tyler Wallus Creations - Pacific Northwest Outdoor Surfaces
