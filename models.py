"""
Database models for panorama viewer application
"""
import os
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import JSON

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Project(db.Model):
    """Project containing a panorama and associated polygons"""
    __tablename__ = 'projects'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    panorama_path = db.Column(db.String(500))
    glb_path = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    polygons = db.relationship('Polygon', backref='project', lazy=True, cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'panorama_path': self.panorama_path,
            'glb_path': self.glb_path,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class Polygon(db.Model):
    """Polygon drawn on panorama with 3D vertices"""
    __tablename__ = 'polygons'
    
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    name = db.Column(db.String(255))
    is_closed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    vertices = db.relationship('Vertex', backref='polygon', lazy=True, cascade='all, delete-orphan', order_by='Vertex.order')
    measurements = db.relationship('Measurement', backref='polygon', lazy=True, cascade='all, delete-orphan')
    
    def to_dict(self, include_vertices=True, include_measurements=False):
        data = {
            'id': self.id,
            'project_id': self.project_id,
            'name': self.name,
            'is_closed': self.is_closed,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
        
        if include_vertices:
            data['vertices'] = [v.to_dict() for v in self.vertices]
        
        if include_measurements:
            data['measurements'] = [m.to_dict() for m in self.measurements]
        
        return data


class Vertex(db.Model):
    """3D vertex on sphere (icosphere vertex)"""
    __tablename__ = 'vertices'
    
    id = db.Column(db.Integer, primary_key=True)
    polygon_id = db.Column(db.Integer, db.ForeignKey('polygons.id'), nullable=False)
    order = db.Column(db.Integer, nullable=False)  # Order in polygon
    
    # 3D world coordinates (on unit sphere)
    x = db.Column(db.Float, nullable=False)
    y = db.Column(db.Float, nullable=False)
    z = db.Column(db.Float, nullable=False)
    
    # Icosphere vertex index (if snapped)
    icosphere_vertex_index = db.Column(db.Integer)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'order': self.order,
            'position': {
                'x': self.x,
                'y': self.y,
                'z': self.z
            },
            'icosphere_vertex_index': self.icosphere_vertex_index
        }


class Measurement(db.Model):
    """Measurement declaration for polygon edges or dimensions"""
    __tablename__ = 'measurements'
    
    id = db.Column(db.Integer, primary_key=True)
    polygon_id = db.Column(db.Integer, db.ForeignKey('polygons.id'), nullable=False)
    
    # Which edge or dimension (vertex indices)
    vertex_a_id = db.Column(db.Integer, db.ForeignKey('vertices.id'))
    vertex_b_id = db.Column(db.Integer, db.ForeignKey('vertices.id'))
    
    # Declared real-world measurement
    value = db.Column(db.Float, nullable=False)  # Numeric value
    unit = db.Column(db.String(20), nullable=False)  # 'feet', 'meters', 'inches', etc.
    
    # Measurement type
    measurement_type = db.Column(db.String(50), default='edge_length')  # 'edge_length', 'area', etc.
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'vertex_a_id': self.vertex_a_id,
            'vertex_b_id': self.vertex_b_id,
            'value': self.value,
            'unit': self.unit,
            'measurement_type': self.measurement_type
        }


class TileSample(db.Model):
    """Tile sample with texture and dimensions"""
    __tablename__ = 'tile_samples'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    
    # Tile physical dimensions
    width = db.Column(db.Float, nullable=False)  # Real-world width
    height = db.Column(db.Float, nullable=False)  # Real-world height
    unit = db.Column(db.String(20), nullable=False)  # 'feet', 'meters', 'inches'
    
    # Texture file path (HD image)
    texture_path = db.Column(db.String(500))
    
    # Tile pattern/layout metadata
    pattern_type = db.Column(db.String(100))  # 'running_bond', 'herringbone', etc.
    pattern_metadata = db.Column(JSON)  # Additional pattern-specific data
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'dimensions': {
                'width': self.width,
                'height': self.height,
                'unit': self.unit
            },
            'texture_path': self.texture_path,
            'pattern_type': self.pattern_type,
            'pattern_metadata': self.pattern_metadata
        }
