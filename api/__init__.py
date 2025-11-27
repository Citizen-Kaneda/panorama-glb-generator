"""
API blueprints package
"""
from flask import Blueprint

def register_blueprints(app):
    """Register all API blueprints with the Flask app"""
    
    # Create blueprints
    projects_bp = Blueprint('projects', __name__, url_prefix='/api/projects')
    polygons_bp = Blueprint('polygons', __name__, url_prefix='/api/polygons')
    measurements_bp = Blueprint('measurements', __name__, url_prefix='/api/measurements')
    tiles_bp = Blueprint('tiles', __name__, url_prefix='/api/tiles')
    geometry_bp = Blueprint('geometry', __name__, url_prefix='/api/geometry')
    
    # Import and initialize route handlers
    from . import projects
    from . import polygons_simple
    from . import measurements_simple
    from . import tiles_simple
    from . import geometry
    
    projects.init_routes(projects_bp)
    polygons_simple.init_routes(polygons_bp)
    measurements_simple.init_routes(measurements_bp)
    tiles_simple.init_routes(tiles_bp)
    geometry.init_routes(geometry_bp)
    
    # Register with app
    app.register_blueprint(projects_bp)
    app.register_blueprint(polygons_bp)
    app.register_blueprint(measurements_bp)
    app.register_blueprint(tiles_bp)
    app.register_blueprint(geometry_bp)
