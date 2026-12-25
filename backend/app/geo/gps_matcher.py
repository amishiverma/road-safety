import os
import csv
import math
import xml.etree.ElementTree as ET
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

def parse_gps_gpx(file_path):
    """Parses a standard GPX XML file and auto-calculates speeds if missing."""
    points = []
    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
        
        # Handle GPX namespaces dynamically
        namespace = ''
        if '}' in root.tag:
            namespace = root.tag.split('}')[0] + '}'
            
        last_time = None
        last_lat, last_lon = None, None
        
        for trkpt in root.findall(f'.//{namespace}trkpt'):
            lat = float(trkpt.attrib['lat'])
            lon = float(trkpt.attrib['lon'])
            
            time_elem = trkpt.find(f'{namespace}time')
            timestamp_str = time_elem.text if time_elem is not None else ''
            
            speed_kmh = 0.0
            
            # If we have valid timestamps, calculate the speed!
            if timestamp_str:
                # GPX format: 2026-12-25T13:48:00Z
                try:
                    current_time = datetime.strptime(timestamp_str.replace('Z', ''), "%Y-%m-%dT%H:%M:%S")
                    if last_time and last_lat and last_lon:
                        time_diff_sec = (current_time - last_time).total_seconds()
                        if time_diff_sec > 0:
                            dist_m = haversine_dist(last_lat, last_lon, lat, lon)
                            speed_kmh = (dist_m / time_diff_sec) * 3.6 # m/s to km/h
                    last_time = current_time
                    last_lat, last_lon = lat, lon
                except ValueError:
                    pass # Ignore if timestamp format is weird
                    
            points.append({
                "timestamp": timestamp_str,
                "lat": lat,
                "lon": lon,
                "speed_kmh": round(speed_kmh, 1)
            })
    except Exception as e:
        print(f"Failed to parse GPX: {e}")
    return points

def parse_gps_file(file_path):
    """Unified entry point for Vrinda's upload API."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == '.gpx':
        return parse_gps_gpx(file_path)
    elif ext == '.csv':
        return parse_gps_csv(file_path)
    else:
        print(f"Unsupported file format: {ext}")
        return []

def generate_synthetic_gps(start_lat, start_lon, end_lat, end_lon, assumed_speed_kmh=60.0):
    """
    FALLBACK MODE: If no GPS file is provided, generate a fake path. 
    Sets synthetic_gps_fallback = True.
    """
    points = []
    total_dist_m = haversine_dist(start_lat, start_lon, end_lat, end_lon)
    speed_mps = assumed_speed_kmh * (1000 / 3600)
    total_time_sec = int(total_dist_m / speed_mps) if speed_mps > 0 else 10
    
    for t in range(total_time_sec + 1):
        fraction = t / total_time_sec if total_time_sec > 0 else 1.0
        points.append({
            "time_sec": t,
            "lat": start_lat + (end_lat - start_lat) * fraction,
            "lon": start_lon + (end_lon - start_lon) * fraction,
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
    """THE BRIDGE TO YASH"""
    if not gps_points:
        return []

    lat_lon_list = [(p['lat'], p['lon']) for p in gps_points]
    radii = smooth_and_calculate_radii(lat_lon_list)
    
    anchor = lat_lon_list[0]
    osm_info = fetch_osm_corridor(anchor[0], anchor[1], radius=1000)
    posted_speed = osm_info.get("posted_speed_kmh", 80.0)

    geo_timeline = []
    for i, p in enumerate(gps_points):
        geo_timeline.append({
            "time_sec": p.get("time_sec", i),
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
    print("Testing Updated GPS Matcher...")
    
    # 1. Test Synthetic GPS
    print("\n1. Synthetic GPS:")
    fake_gps = generate_synthetic_gps(19.0760, 72.8777, 19.0800, 72.8800)
    timeline = build_geo_timeline(fake_gps, is_synthetic=True)
    print(f"Created {len(timeline)} timeline points. First point speed: {timeline[0]['actual_speed_kmh']} km/h")
    
    # 2. Test File Dispatcher (Mocking a missing file to ensure it doesn't crash)
    print("\n2. GPX/CSV File Dispatcher:")
    fake_csv = parse_gps_file("missing_route.csv")
    fake_gpx = parse_gps_file("missing_route.gpx")
    print(f"Safe failure check passed. Returns empty lists: CSV={fake_csv}, GPX={fake_gpx}")