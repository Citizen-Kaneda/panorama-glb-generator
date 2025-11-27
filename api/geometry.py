"""
Geometry Analysis API

Endpoints for analyzing polygon edges and inferring measurements.
"""

from flask import request, jsonify
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from geometry_analyzer import (
    analyze_edges_simple,
    calculate_scale_from_locked,
    infer_edge_lengths,
    recalculate_edges,
    measure_distance,
    measure_polygon_area,
    measure_all_edges
)


def init_routes(bp):
    """Initialize geometry API routes on the given blueprint"""
    
    @bp.route('/analyze', methods=['POST'])
    def analyze_polygon():
        """
        Analyze a polygon to get edge lengths and find shortest edge.
        
        Request body:
        {
            "vertices": [[x1, y1], [x2, y2], ...]
        }
        
        Response:
        {
            "success": true,
            "edges": [
                {
                    "index": 0,
                    "start": [x, y],
                    "end": [x, y],
                    "length_pixels": 123.45,
                    "midpoint": [x, y],
                    "locked": false,
                    "inches": null
                },
                ...
            ],
            "shortest_edge_index": 2,
            "edge_count": 4
        }
        """
        try:
            data = request.get_json()
            
            if not data or 'vertices' not in data:
                return jsonify({'success': False, 'error': 'Missing vertices data'}), 400
            
            vertices = data['vertices']
            
            if len(vertices) < 3:
                return jsonify({'success': False, 'error': 'Need at least 3 vertices'}), 400
            
            vertices_tuples = [tuple(v) for v in vertices]
            
            result = analyze_edges_simple(vertices_tuples)
            
            if result is None:
                return jsonify({
                    'success': False, 
                    'error': 'Could not analyze polygon'
                }), 200
            
            return jsonify({
                'success': True,
                **result
            })
            
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500
    
    @bp.route('/calibrate', methods=['POST'])
    def calibrate():
        """
        Lock an edge with user measurement and recalculate all unlocked edges.
        
        Request body:
        {
            "edges": [...],  // current edge data from analyze or previous calibrate
            "updated_edge_index": 2,
            "inches": 36.0
        }
        
        Response:
        {
            "success": true,
            "edges": [...],  // updated edges with inferred values
            "scale_inches_per_pixel": 0.25
        }
        """
        try:
            data = request.get_json()
            
            if not data:
                return jsonify({'success': False, 'error': 'Missing request data'}), 400
            
            edges = data.get('edges')
            updated_index = data.get('updated_edge_index')
            inches = data.get('inches')
            
            if edges is None or updated_index is None or inches is None:
                return jsonify({'success': False, 'error': 'Missing edges, updated_edge_index, or inches'}), 400
            
            updated_edges, scale = recalculate_edges(edges, int(updated_index), float(inches))
            
            return jsonify({
                'success': True,
                'edges': updated_edges,
                'scale_inches_per_pixel': scale
            })
            
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500
    
    @bp.route('/measure', methods=['POST'])
    def measure():
        """
        Calculate real-world measurements using calibration.
        
        Request body:
        {
            "calibration": {...},
            "vertices": [[x1, y1], ...],
            "measure_type": "all"  // "all", "edges", "area", or "distance"
        }
        """
        try:
            data = request.get_json()
            
            if not data:
                return jsonify({'success': False, 'error': 'Missing request data'}), 400
            
            calibration = data.get('calibration')
            vertices = data.get('vertices')
            measure_type = data.get('measure_type', 'all')
            
            if not calibration or not vertices:
                return jsonify({'success': False, 'error': 'Missing calibration or vertices'}), 400
            
            vertices_tuples = [tuple(v) for v in vertices]
            
            result = {'success': True}
            
            if measure_type in ['all', 'edges']:
                result['edges'] = measure_all_edges(vertices_tuples, calibration)
            
            if measure_type in ['all', 'area']:
                area_sq_inches = measure_polygon_area(vertices_tuples, calibration)
                result['area_sq_inches'] = area_sq_inches
                result['area_sq_feet'] = area_sq_inches / 144
            
            if measure_type == 'distance' and 'point1' in data and 'point2' in data:
                p1 = tuple(data['point1'])
                p2 = tuple(data['point2'])
                dist = measure_distance(p1, p2, calibration)
                result['distance_inches'] = dist
                result['distance_feet'] = dist / 12
            
            return jsonify(result)
            
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500
