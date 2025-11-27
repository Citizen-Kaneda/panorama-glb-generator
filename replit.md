# Overview

The Panorama GLB Generator is a Flask-based web application designed to create and display immersive 360° panoramic experiences using 3D visualization. It processes multiple equirectangular panorama images, generates textured GLB (3D model) files, and presents them in an interactive 3D viewer. The system also includes a sophisticated polygon drawing and measurement tool for calibrating floor plans within the panoramic environment, aiming to streamline the process of generating tile patterns aligned with real-world geometry. This project enables users to visualize and plan flooring layouts accurately within a virtual representation of their space.

# User Preferences

Preferred communication style: Simple, everyday language.
No references to specific companies or manufacturers in the interface or code.
Clean 3D viewer with no debug/preview text visible.
Zoom constrained to original viewing distance (pinch zoom-out stops at default level).

# System Architecture

## UI/UX Decisions
- **Loading Experience**: Branded loading screen with a circular SVG progress bar showing real-time GLB download percentage, replacing generic loading indicators. Splash screen uses the Anton font for "TYLER WALLUS CREATIONS" and "Pacific Northwest Outdoor Surfaces".
- **Input Design**: Minimalist 3D-pinned input fields for edge measurements, with dark backgrounds, compact size, and integer-only display with "IN" suffix. On focus, the suffix is removed, and a native number pad is invoked on mobile.
- **Visual Feedback**: Polygon vertices are represented by numbered blue circles, with the first vertex being a red circle. Closed polygons have green edges and a semi-transparent green fill. Inferred measurement values are dimmed, while user-entered values are full opacity.
- **Undo System**: A prominent red circular "Back" button with a glow effect provides a multi-stage undo mechanism for drawing, measurements, and tile patterns.
- **Tile Pattern Visualization**: Tile patterns are rendered with an opaque green fill, clipped to the polygon boundary, and display grid lines between tiles.

## Technical Implementations
- **3D Viewer**: Utilizes Google `model-viewer` (based on Three.js) for WebGL rendering of GLB files.
- **Panorama Geometry**: An icosphere (geodesic sphere) with 40,962 vertices at subdivision level 6 serves as the base geometry for panorama projection.
- **Texture Mapping**: Equirectangular panorama textures (4000x2000) are UV-mapped onto the icosphere with left-right and top-bottom edge blending for seamless viewing.
- **Camera System**: A Three.js `PerspectiveCamera` is positioned inside the sphere, with manual rotation and tilt only. Zoom is locked, and pan is disabled. The camera syncs with `model-viewer`'s orbit/FOV parameters.
- **Polyline Drawing Tool**: Enables users to draw polygons on the panorama using double-tap interactions for vertex placement. Vertices automatically snap to the nearest icosphere vertex intersections upon completion. Real-time dragging of vertices is supported, with dynamic recalculation of measurements.
- **Measurement System**: Direct edge measurement inputs allow users to enter a single measurement, with the system inferring and displaying all other edge lengths live. This uses a backend API for geometry analysis and calibration.
- **Tile Pattern Generation**: An algorithm identifies the longest edge of a calibrated polygon and aligns a 24x24" tile pattern to that edge direction, centered on the polygon centroid. Users can drag (long-press) and rotate (two-finger gesture) the tile pattern. Rotation snaps to polygon edge angles within 5° threshold, with golden glow highlighting the snapped edge. Build button appears 1 second after entering any measurement. Measurements remain editable with tiles visible, triggering automatic tile regeneration.
- **Gesture Control**: Comprehensive blocking of browser/OS gestures (e.g., pull-to-refresh, overscroll, double-tap zoom, right-click, keyboard scroll, viewport zoom) within the viewer bounds to ensure dedicated interaction with the 3D environment.
- **Real-time Updates**: Measurements and polygon geometry update in real-time during vertex dragging or input edits.

## Feature Specifications
- **Panorama Processing**: Stitches multiple drone images into a single equirectangular panorama, normalizes the aspect ratio, adds a blank top pole if necessary, and applies automatic color correction (contrast, saturation, brightness).
- **GLB Generation**: Creates GLB files with the processed panorama embedded as a texture, utilizing `Trimesh` for sphere geometry and `NumPy` for positioning.
- **API Endpoints**: RESTful API for geometry analysis (`/api/geometry/analyze`), calibration (`/api/geometry/calibrate`), and measurement application (`/api/geometry/measure`).

## System Design Choices
- **Backend**: Flask with Gunicorn server for the REST API.
- **Frontend**: WebGL-based 3D viewer for interactive user experience.
- **3D Model Format**: GLB (glTF Binary) for efficient 3D model delivery.
- **Version Management**: Three.js v0.152.x ES6 modules are used, matching `model-viewer`'s bundled version to prevent conflicts.

# External Dependencies

- **Flask**: Python web framework for backend.
- **Gunicorn**: WSGI application server for Flask.
- **Google Model-Viewer**: JavaScript library for displaying interactive 3D models on the web.
- **Trimesh**: Python library for 3D mesh operations, used for sphere geometry creation and GLB generation.
- **NumPy**: Python library for numerical computing.
- **Shapely**: Python library for geometric object manipulation and analysis, used for polygon analysis and measurement calibration.
- **PIL (Pillow)**: Python Imaging Library for image processing.
- **Google Fonts**: Provides the "Anton" font for branding elements.
- **libglvnd**: OpenGL vendor-neutral dispatch layer for 3D rendering.