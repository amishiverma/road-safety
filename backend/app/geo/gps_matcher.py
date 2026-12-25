import csv
import math
from datetime import datetime
from .osm_fetcher import smooth_and_calculate_radii, fetch_osm_corridor

def parse_gps_csv(file_path):
    """Parses a CSV file containing: timestamp,lat,lon,speed_kmh"""
    points = []
    try:
        with open(file_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                points.append({
                    "timestamp": row.get('timestamp', ''),
                    "lat": float(row['lat']),
                    "lon": float(row['lon']),
                    "speed_kmh": float(row.get('speed_kmh', 0.0))
                })
    except Exception as e:
        print(f"Failed to parse CSV: {e}")
    return points

def generate_synthetic_gps(start_lat, start_lon, end_lat, end_lon, assumed_speed_kmh=60.0):
    """
    FALLBACK MODE: If no GPS file is provided, generate a fake straight-line path 
    between two points at a constant speed. Sets synthetic_gps_fallback = True.
    """
    # Simple straight-line interpolation for MVP
    points = []
    total_dist_m = haversine_dist(start_lat, start_lon, end_lat, end_lon)
    speed_mps = assumed_speed_kmh * (1000 / 3600)
    total_time_sec = int(total_dist_m / speed_mps) if speed_mps > 0 else 10
    
    for t in range(total_time_sec + 1):
        # Linear interpolation
        fraction = t / total_time_sec if total_time_sec > 0 else 1.0
        cur_lat = start_lat + (end_lat - start_lat) * fraction
        cur_lon = start_lon + (end_lon - start_lon) * fraction
        
        points.append({
            "time_sec": t,
            "lat": cur_lat,
            "lon": cur_lon,
            "actual_speed_kmh": assumed_speed_kmh
        })
        
    return points

def haversine_dist(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def build_geo_timeline(gps_points, is_synthetic, is_wet_or_low_vis=False):
    """
    THE BRIDGE TO YASH: Takes raw points, calculates curvature and speeds, 
    and outputs the exact JSON array Yash's physics engine expects.
    """
    if not gps_points:
        return []

    lat_lon_list = [(p['lat'], p['lon']) for p in gps_points]
    
    # 1. Calculate Radii (Noise-guarded) using Phase 1 code
    radii = smooth_and_calculate_radii(lat_lon_list)
    
    # 2. Fetch OSM Info (Using the first point as the corridor anchor for MVP)
    anchor = lat_lon_list[0]
    osm_info = fetch_osm_corridor(anchor[0], anchor[1], radius=1000)
    posted_speed = osm_info.get("posted_speed_kmh", 80.0)

    # 3. Build the final timeline matching the strictly frozen API contract
    geo_timeline = []
    for i, p in enumerate(gps_points):
        geo_timeline.append({
            "time_sec": p.get("time_sec", i), # Fallback to index if no time
            "lat": p["lat"],
            "lon": p["lon"],
            "actual_speed_kmh": p.get("actual_speed_kmh", p.get("speed_kmh", 0.0)),
            "curve_radius_m": radii[i],
            "posted_speed_kmh": posted_speed,
            "is_wet_or_low_vis": is_wet_or_low_vis,
            "synthetic_gps_fallback": is_synthetic
        })
        
    return geo_timeline

# --- TESTING BLOCK ---
if __name__ == "__main__":
    print("Testing Synthetic GPS Generation...")
    # Generate fake route from Mumbai point A to point B
    fake_gps = generate_synthetic_gps(19.0760, 72.8777, 19.0800, 72.8800)
    
    print("Building Geo Timeline for Yash's Engine...")
    timeline = build_geo_timeline(fake_gps, is_synthetic=True, is_wet_or_low_vis=False)
    
    # Print the first and last point to verify contract
    print(f"Timeline Length: {len(timeline)} seconds")
    print("First Point:", timeline[0])
    print("Last Point:", timeline[-1])