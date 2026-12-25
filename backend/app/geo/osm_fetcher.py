import os
import json
import math
import hashlib

# Constants
CACHE_DIR = os.path.join(os.path.dirname(__file__), "../../storage/outputs")
DEFAULT_SPEED_KMH = 80.0  # IRC Default for Rural Highway if OSM missing maxspeed

def haversine(lat1, lon1, lat2, lon2):
    """Calculate distance between two lat/lon points in meters."""
    R = 6371000  # Earth radius in meters
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def compute_menger_curvature(p1, p2, p3):
    """
    Computes curve radius in meters using 3 points (Menger Curvature).
    p = (lat, lon)
    """
    a = haversine(p1[0], p1[1], p2[0], p2[1])
    b = haversine(p2[0], p2[1], p3[0], p3[1])
    c = haversine(p1[0], p1[1], p3[0], p3[1])
    
    # Noise Guard / Clamping: If points are too close, it's noise.
    if a < 1.0 or b < 1.0:
        return 10000.0  # Essentially a straight line (10km radius)

    # Heron's formula for Area of triangle
    s = (a + b + c) / 2.0
    area_sq = s * (s - a) * (s - b) * (s - c)
    
    # Collinear guard: Area is 0 or negative due to floating point
    if area_sq <= 1e-5:
        return 10000.0
        
    area = math.sqrt(area_sq)
    radius = (a * b * c) / (4.0 * area)
    
    # Cap radius to 10,000m (straight road)
    return min(radius, 10000.0)

def smooth_and_calculate_radii(lat_lon_list):
    """Takes a list of (lat, lon), applies a basic moving average, and computes radius per point."""
    if len(lat_lon_list) < 3:
        return [10000.0] * len(lat_lon_list)

    radii = [10000.0] # First point has no curvature
    
    # Moving average smoothing (Window size 3) to prevent GPS jitter from causing fake hairpins
    smoothed = []
    for i in range(len(lat_lon_list)):
        if i == 0 or i == len(lat_lon_list) - 1:
            smoothed.append(lat_lon_list[i])
        else:
            avg_lat = (lat_lon_list[i-1][0] + lat_lon_list[i][0] + lat_lon_list[i+1][0]) / 3
            avg_lon = (lat_lon_list[i-1][1] + lat_lon_list[i][1] + lat_lon_list[i+1][1]) / 3
            smoothed.append((avg_lat, avg_lon))

    # Calculate Menger curvature on smoothed nodes
    for i in range(1, len(smoothed) - 1):
        r = compute_menger_curvature(smoothed[i-1], smoothed[i], smoothed[i+1])
        radii.append(r)
        
    radii.append(10000.0) # Last point has no curvature
    return radii

def fetch_osm_corridor(lat, lon, radius=500):
    """
    Fetches OSM graph for a point. Uses a deterministic cache so offline demos don't fail.
    """
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_key = hashlib.md5(f"{lat}_{lon}_{radius}".encode()).hexdigest()
    cache_file = os.path.join(CACHE_DIR, f"osm_cache_{cache_key}.json")
    
    if os.path.exists(cache_file):
        print(f"Loaded OSM from cache: {cache_file}")
        with open(cache_file, "r") as f:
            return json.load(f)

    print(f"Fetching OSM data from network for {lat}, {lon}...")
    try:
        import osmnx as ox

        # Fetch road network
        G = ox.graph_from_point((lat, lon), dist=radius, network_type='drive')
        
        # Extract basic info
        edges = ox.graph_to_gdfs(G, nodes=False)
        
        # Determine posted speed
        speeds = []
        if 'maxspeed' in edges.columns:
            for s in edges['maxspeed'].dropna():
                if isinstance(s, list):
                    speeds.append(float(s[0]))
                elif isinstance(s, str) and s.isdigit():
                    speeds.append(float(s))
        
        avg_speed = sum(speeds) / len(speeds) if speeds else DEFAULT_SPEED_KMH
        
        data = {
            "posted_speed_kmh": avg_speed,
            "has_junctions": len(G.nodes) > 2, # simplified heuristic
            "cache_key": cache_key
        }
        
        with open(cache_file, "w") as f:
            json.dump(data, f)
            
        return data
        
    except Exception as e:
        print(f"OSM Fetch Failed: {e}")
        # Return strict fallback matching our API contract
        return {
            "posted_speed_kmh": DEFAULT_SPEED_KMH,
            "has_junctions": False,
            "cache_key": "fallback"
        }

# --- TESTING BLOCK ---
if __name__ == "__main__":
    # Test Data: A sharp right turn (fake coordinates)
    test_points = [
        (19.0760, 72.8777),
        (19.0765, 72.8777), # Moving North
        (19.0765, 72.8782)  # Sharp turn East
    ]
    radii = smooth_and_calculate_radii(test_points)
    print("Test Radii (Meters):", radii)
    
    # Test OSM Fetch (Mumbai coords)
    osm_data = fetch_osm_corridor(19.0760, 72.8777)
    print("Test OSM Data:", osm_data)