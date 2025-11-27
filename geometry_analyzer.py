"""
Geometry Analyzer Module

Analyzes closed polygons for edge measurements and calibration.
Uses Shapely for geometric calculations.

Key Functions:
- analyze_polygon_edges: Get all edge lengths in pixels
- calculate_edge_calibration: Infer edge lengths from user measurements
- recalculate_from_locked: Recalculate unlocked edges when user provides corrections
"""

import math
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points


def analyze_edges_simple(vertices_2d):
    """
    Simple edge analysis for measurement UI.
    
    Args:
        vertices_2d: List of (x, y) tuples representing polygon vertices
        
    Returns:
        Dictionary with edge data, shortest edge index, and midpoints for UI
    """
    if len(vertices_2d) < 3:
        return None
    
    edges = []
    n = len(vertices_2d)
    
    for i in range(n):
        start = vertices_2d[i]
        end = vertices_2d[(i + 1) % n]
        length_pixels = math.sqrt((end[0] - start[0])**2 + (end[1] - start[1])**2)
        midpoint = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        
        edges.append({
            'index': i,
            'start': list(start),
            'end': list(end),
            'length_pixels': length_pixels,
            'midpoint': list(midpoint),
            'locked': False,
            'inches': None
        })
    
    # Find shortest edge
    shortest_idx = min(range(len(edges)), key=lambda i: edges[i]['length_pixels'])
    
    return {
        'edges': edges,
        'shortest_edge_index': shortest_idx,
        'edge_count': n
    }


def calculate_scale_from_locked(edges):
    """
    Calculate average scale from all locked (user-entered) measurements.
    
    Args:
        edges: List of edge dictionaries with 'locked', 'inches', and 'length_pixels'
        
    Returns:
        Average scale in inches per pixel, or None if no locked edges
    """
    locked_edges = [e for e in edges if e.get('locked') and e.get('inches')]
    
    if not locked_edges:
        return None
    
    scales = []
    for e in locked_edges:
        if e['length_pixels'] > 0:
            scales.append(e['inches'] / e['length_pixels'])
    
    if not scales:
        return None
    
    return sum(scales) / len(scales)


def infer_edge_lengths(edges, scale_inches_per_pixel):
    """
    Apply scale to infer lengths of all unlocked edges.
    
    Args:
        edges: List of edge dictionaries
        scale_inches_per_pixel: Calibration scale
        
    Returns:
        Updated edges list with inferred 'inches' values for unlocked edges
    """
    result = []
    for e in edges:
        edge_copy = dict(e)
        if not edge_copy.get('locked'):
            edge_copy['inches'] = round(edge_copy['length_pixels'] * scale_inches_per_pixel, 1)
        result.append(edge_copy)
    return result


def recalculate_edges(edges, updated_edge_index, new_inches_value):
    """
    Lock an edge with user's value and recalculate all unlocked edges.
    
    Args:
        edges: Current edge list
        updated_edge_index: Index of edge user just edited
        new_inches_value: User's measurement in inches
        
    Returns:
        Updated edges with recalculated unlocked values
    """
    # Lock the updated edge
    result = []
    for i, e in enumerate(edges):
        edge_copy = dict(e)
        if i == updated_edge_index:
            edge_copy['locked'] = True
            edge_copy['inches'] = new_inches_value
        result.append(edge_copy)
    
    # Calculate new scale from all locked edges
    scale = calculate_scale_from_locked(result)
    
    if scale:
        # Apply to unlocked edges
        result = infer_edge_lengths(result, scale)
    
    return result, scale


def normalize_angle(angle):
    """Normalize angle to range [0, π) for parallel comparison."""
    angle = angle % math.pi
    return angle


def edge_angle(p1, p2):
    """Calculate the angle of an edge from p1 to p2."""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    return math.atan2(dy, dx)


def are_approximately_parallel(angle1, angle2, tolerance_degrees=10):
    """Check if two edges are approximately parallel within tolerance."""
    a1 = normalize_angle(angle1)
    a2 = normalize_angle(angle2)
    
    diff = abs(a1 - a2)
    diff = min(diff, math.pi - diff)
    
    tolerance_rad = math.radians(tolerance_degrees)
    return diff < tolerance_rad


def perpendicular_distance_point_to_line(point, line_start, line_end):
    """Calculate perpendicular distance from a point to a line."""
    line = LineString([line_start, line_end])
    pt = Point(point)
    return line.distance(pt)


def find_perpendicular_foot(point, line_start, line_end):
    """Find the foot of perpendicular from point to line."""
    line = LineString([line_start, line_end])
    pt = Point(point)
    nearest = nearest_points(pt, line)[1]
    return (nearest.x, nearest.y)


def analyze_polygon_edges(vertices):
    """
    Analyze polygon edges and return edge information.
    
    Args:
        vertices: List of (x, y) tuples representing polygon vertices
        
    Returns:
        List of edge dictionaries with start, end, angle, and index
    """
    edges = []
    n = len(vertices)
    
    for i in range(n):
        start = vertices[i]
        end = vertices[(i + 1) % n]
        angle = edge_angle(start, end)
        length = math.sqrt((end[0] - start[0])**2 + (end[1] - start[1])**2)
        
        edges.append({
            'index': i,
            'start': start,
            'end': end,
            'start_vertex_index': i,
            'end_vertex_index': (i + 1) % n,
            'angle': angle,
            'length': length
        })
    
    return edges


def find_parallel_edge_pairs(edges, tolerance_degrees=10):
    """
    Find all pairs of approximately parallel edges.
    
    Args:
        edges: List of edge dictionaries from analyze_polygon_edges
        tolerance_degrees: Angle tolerance for considering edges parallel
        
    Returns:
        List of (edge1, edge2, angle_diff) tuples sorted by angle similarity
    """
    parallel_pairs = []
    n = len(edges)
    
    for i in range(n):
        for j in range(i + 2, n):
            if j == (i + n - 1) % n:
                continue
                
            if are_approximately_parallel(edges[i]['angle'], edges[j]['angle'], tolerance_degrees):
                a1 = normalize_angle(edges[i]['angle'])
                a2 = normalize_angle(edges[j]['angle'])
                diff = abs(a1 - a2)
                diff = min(diff, math.pi - diff)
                
                parallel_pairs.append({
                    'edge1': edges[i],
                    'edge2': edges[j],
                    'angle_diff_degrees': math.degrees(diff)
                })
    
    parallel_pairs.sort(key=lambda x: x['angle_diff_degrees'])
    return parallel_pairs


def find_intersection_corners(edge, all_edges, vertices):
    """
    Find the corner vertices where an edge meets adjacent edges.
    
    Returns:
        List of corner info dictionaries with vertex position and index
    """
    corners = []
    
    corners.append({
        'vertex': edge['start'],
        'vertex_index': edge['start_vertex_index'],
        'position': 'start'
    })
    
    corners.append({
        'vertex': edge['end'],
        'vertex_index': edge['end_vertex_index'],
        'position': 'end'
    })
    
    return corners


def select_measurement_points(parallel_pair, vertices):
    """
    Select optimal measurement points for calibration.
    
    Priority: Both measurements at corners (intersections) when possible.
    Fallback: One corner + one mid-edge point.
    
    Args:
        parallel_pair: Dictionary with edge1 and edge2
        vertices: Original polygon vertices
        
    Returns:
        Dictionary with two measurement configurations
    """
    edge1 = parallel_pair['edge1']
    edge2 = parallel_pair['edge2']
    
    corners1 = [edge1['start'], edge1['end']]
    corners2 = [edge2['start'], edge2['end']]
    
    corner1 = corners1[0]
    corner2 = corners2[0]
    max_distance = 0
    
    for c1 in corners1:
        for c2 in corners2:
            dist = math.sqrt((c2[0] - c1[0])**2 + (c2[1] - c1[1])**2)
            if dist > max_distance:
                max_distance = dist
                corner1 = c1
                corner2 = c2
    
    foot1 = find_perpendicular_foot(corner1, edge2['start'], edge2['end'])
    
    remaining_corners1 = [c for c in corners1 if c != corner1]
    remaining_corners2 = [c for c in corners2 if c != corner2]
    
    second_pair = False
    second_corner1 = None
    second_foot1 = None
    mid1 = None
    
    if remaining_corners1 and remaining_corners2:
        second_max_dist = 0
        for c1 in remaining_corners1:
            for c2 in remaining_corners2:
                dist = math.sqrt((c2[0] - c1[0])**2 + (c2[1] - c1[1])**2)
                if dist > second_max_dist:
                    second_max_dist = dist
                    second_corner1 = c1
                    second_pair = True
        
        if second_corner1:
            second_foot1 = find_perpendicular_foot(second_corner1, edge2['start'], edge2['end'])
    
    if not second_pair or second_corner1 is None:
        mid1 = ((edge1['start'][0] + edge1['end'][0]) / 2,
                (edge1['start'][1] + edge1['end'][1]) / 2)
        second_corner1 = mid1
        second_foot1 = find_perpendicular_foot(mid1, edge2['start'], edge2['end'])
    
    measurement1 = {
        'origin': corner1,
        'origin_type': 'corner',
        'target_foot': foot1,
        'target_edge': edge2,
        'distance_pixels': perpendicular_distance_point_to_line(corner1, edge2['start'], edge2['end'])
    }
    
    origin2 = second_corner1 if second_pair else mid1
    measurement2 = {
        'origin': origin2,
        'origin_type': 'corner' if second_pair else 'mid_edge',
        'target_foot': second_foot1,
        'target_edge': edge2,
        'distance_pixels': perpendicular_distance_point_to_line(origin2, edge2['start'], edge2['end'])
    }
    
    baseline_distance = math.sqrt(
        (measurement2['origin'][0] - measurement1['origin'][0])**2 +
        (measurement2['origin'][1] - measurement1['origin'][1])**2
    )
    
    return {
        'measurement1': measurement1,
        'measurement2': measurement2,
        'baseline_distance_pixels': baseline_distance,
        'parallel_pair': parallel_pair
    }


def analyze_polygon_for_calibration(vertices_2d):
    """
    Main entry point: Analyze a polygon and return measurement configuration.
    
    Args:
        vertices_2d: List of (x, y) tuples in tangent plane coordinates
        
    Returns:
        Dictionary with measurement points and metadata, or None if no parallel edges found
    """
    if len(vertices_2d) < 3:
        return None
    
    edges = analyze_polygon_edges(vertices_2d)
    
    parallel_pairs = find_parallel_edge_pairs(edges, tolerance_degrees=15)
    
    if not parallel_pairs:
        parallel_pairs = find_parallel_edge_pairs(edges, tolerance_degrees=25)
    
    if not parallel_pairs:
        return None
    
    best_pair = parallel_pairs[0]
    
    measurements = select_measurement_points(best_pair, vertices_2d)
    
    return {
        'success': True,
        'measurements': measurements,
        'edge1': best_pair['edge1'],
        'edge2': best_pair['edge2'],
        'angle_diff_degrees': best_pair['angle_diff_degrees'],
        'all_parallel_pairs': len(parallel_pairs)
    }


def calculate_calibration(measurement1_inches, measurement2_inches, measurement_config):
    """
    Calculate calibration parameters from user-provided measurements.
    
    Args:
        measurement1_inches: First measurement in inches (user input)
        measurement2_inches: Second measurement in inches (user input)
        measurement_config: Configuration from analyze_polygon_for_calibration
        
    Returns:
        Calibration dictionary with scale factors and angle correction
    """
    m1 = measurement_config['measurements']['measurement1']
    m2 = measurement_config['measurements']['measurement2']
    baseline = measurement_config['measurements']['baseline_distance_pixels']
    
    pixels1 = m1['distance_pixels']
    pixels2 = m2['distance_pixels']
    
    scale1 = measurement1_inches / pixels1 if pixels1 > 0 else 0
    scale2 = measurement2_inches / pixels2 if pixels2 > 0 else 0
    average_scale = (scale1 + scale2) / 2
    
    delta_inches = measurement2_inches - measurement1_inches
    baseline_inches = baseline * average_scale
    
    if baseline_inches > 0:
        angle_radians = math.atan(delta_inches / baseline_inches)
        angle_degrees = math.degrees(angle_radians)
    else:
        angle_radians = 0
        angle_degrees = 0
    
    if average_scale > 0:
        scale_variance = abs(scale1 - scale2) / average_scale
        confidence = 'high' if scale_variance < 0.1 else 'medium'
    else:
        confidence = 'low'
    
    return {
        'scale_inches_per_pixel': average_scale,
        'scale_pixels_per_inch': 1 / average_scale if average_scale > 0 else 0,
        'angle_correction_degrees': angle_degrees,
        'angle_correction_radians': angle_radians,
        'measurement1_inches': measurement1_inches,
        'measurement2_inches': measurement2_inches,
        'baseline_inches': baseline_inches,
        'confidence': confidence
    }


def measure_distance(point1, point2, calibration):
    """
    Calculate real-world distance between two points using calibration.
    
    Args:
        point1: (x, y) in pixels
        point2: (x, y) in pixels
        calibration: Calibration dictionary from calculate_calibration
        
    Returns:
        Distance in inches
    """
    dx = point2[0] - point1[0]
    dy = point2[1] - point1[1]
    pixel_distance = math.sqrt(dx*dx + dy*dy)
    
    return pixel_distance * calibration['scale_inches_per_pixel']


def measure_polygon_area(vertices, calibration):
    """
    Calculate real-world area of a polygon using calibration.
    
    Args:
        vertices: List of (x, y) tuples in pixels
        calibration: Calibration dictionary from calculate_calibration
        
    Returns:
        Area in square inches
    """
    poly = Polygon(vertices)
    pixel_area = poly.area
    
    scale_squared = calibration['scale_inches_per_pixel'] ** 2
    return pixel_area * scale_squared


def measure_all_edges(vertices, calibration):
    """
    Calculate real-world length of all polygon edges.
    
    Args:
        vertices: List of (x, y) tuples in pixels
        calibration: Calibration dictionary
        
    Returns:
        List of edge lengths in inches
    """
    edges = []
    n = len(vertices)
    
    for i in range(n):
        p1 = vertices[i]
        p2 = vertices[(i + 1) % n]
        length_inches = measure_distance(p1, p2, calibration)
        edges.append({
            'edge_index': i,
            'start_vertex': i,
            'end_vertex': (i + 1) % n,
            'length_inches': length_inches,
            'length_feet': length_inches / 12
        })
    
    return edges


def calculate_polygon_centroid(vertices):
    """
    Calculate the centroid (center of mass) of a polygon.
    
    Args:
        vertices: List of (x, y) tuples in pixels
        
    Returns:
        Tuple (cx, cy) representing the centroid
    """
    if len(vertices) < 3:
        return None
    
    cx = sum(v[0] for v in vertices) / len(vertices)
    cy = sum(v[1] for v in vertices) / len(vertices)
    
    return (cx, cy)
