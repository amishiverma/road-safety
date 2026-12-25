from .osm_fetcher import haversine

def aggregate_blackspots(telemetry_data, speed_tolerance=5.0, distance_threshold_m=100.0):
    """
    Clusters risky frames from Yash's engine into contiguous blackspots.
    telemetry_data: List of dictionaries (frame-by-frame output).
    """
    blackspots = []
    current_cluster = []

    def close_cluster(cluster):
        if not cluster: return None
        
        # Calculate cluster metrics
        start_sec = cluster[0]['time_sec']
        end_sec = cluster[-1]['time_sec']
        peak_excess = 0
        hazards_found = []
        
        lat_sum = 0
        lon_sum = 0
        
        for frame in cluster:
            # Calculate speed excess
            excess = frame.get('actual_speed_kmh', 0) - frame.get('safe_speed_kmh', 100)
            if excess > peak_excess:
                peak_excess = excess
                
            # Collect CV hazards (Pedestrians, cattle, etc.)
            if frame.get('hazards'):
                hazards_found.extend(frame['hazards'])
            
            lat_sum += frame['lat']
            lon_sum += frame['lon']
            
        # Determine the primary cause for Vrinda's Intervention budget planner
        primary_cause = "Speeding"
        if hazards_found:
            # Find the most common hazard in this cluster
            primary_cause = max(set(hazards_found), key=hazards_found.count)
            
        # Get the geographical center of the blackspot
        center_lat = lat_sum / len(cluster)
        center_lon = lon_sum / len(cluster)
        
        # High severity if excessive speeding (>15kmh over) or VRUs/Animals present
        severity = "high" if (peak_excess > 15 or hazards_found) else "medium"
        
        return {
            "id": f"bs_{start_sec}_{end_sec}",
            "lat": center_lat,
            "lon": center_lon,
            "start_sec": start_sec,
            "end_sec": end_sec,
            "peak_excess_kmh": round(peak_excess, 1),
            "primary_cause": primary_cause,
            "severity": severity
            # Note: Vrinda will add 'snapshot_url' and 'recommended_fix' to this later!
        }

    for frame in telemetry_data:
        actual = frame.get('actual_speed_kmh', 0)
        safe = frame.get('safe_speed_kmh', 100)
        hazards = frame.get('hazards', [])
        
        # Frame is risky if speeding OR if Yash's CV detected a hazard
        is_risky = (actual > safe + speed_tolerance) or len(hazards) > 0
        
        if is_risky:
            if not current_cluster:
                current_cluster.append(frame)
            else:
                # Check distance to the last frame in the current cluster
                last_frame = current_cluster[-1]
                dist = haversine(last_frame['lat'], last_frame['lon'], frame['lat'], frame['lon'])
                
                if dist <= distance_threshold_m:
                    current_cluster.append(frame)
                else:
                    # Distance too large, close current cluster and start a new one
                    bs = close_cluster(current_cluster)
                    if bs: blackspots.append(bs)
                    current_cluster = [frame]
        else:
            # Not risky, so if we were building a cluster, close it
            if current_cluster:
                bs = close_cluster(current_cluster)
                if bs: blackspots.append(bs)
                current_cluster = []
                
    # Close any remaining cluster at the very end of the video
    if current_cluster:
        bs = close_cluster(current_cluster)
        if bs: blackspots.append(bs)
        
    return blackspots

# --- TESTING BLOCK ---
if __name__ == "__main__":
    print("Testing Blackspot Aggregator...")
    
    # Mocking Yash's output (3 risky frames close together, then a gap, then 1 risky frame)
    mock_telemetry = [
        {"time_sec": 1, "lat": 19.0760, "lon": 72.8777, "actual_speed_kmh": 90, "safe_speed_kmh": 60, "hazards": []},
        {"time_sec": 2, "lat": 19.0761, "lon": 72.8778, "actual_speed_kmh": 92, "safe_speed_kmh": 60, "hazards": []},
        {"time_sec": 3, "lat": 19.0762, "lon": 72.8779, "actual_speed_kmh": 85, "safe_speed_kmh": 60, "hazards": ["cattle"]},
        # --- SAFE GAP ---
        {"time_sec": 4, "lat": 19.0770, "lon": 72.8790, "actual_speed_kmh": 60, "safe_speed_kmh": 60, "hazards": []},
        # --- NEW HAZARD (far away) ---
        {"time_sec": 5, "lat": 19.0800, "lon": 72.8800, "actual_speed_kmh": 50, "safe_speed_kmh": 50, "hazards": ["pedestrian"]}
    ]
    
    results = aggregate_blackspots(mock_telemetry)
    print(f"Total Blackspots Identified: {len(results)}")
    for i, bs in enumerate(results):
        print(f"\nCluster {i+1}:")
        print(f"  Cause: {bs['primary_cause']}")
        print(f"  Peak Excess Speed: {bs['peak_excess_kmh']} km/h")
        print(f"  Severity: {bs['severity']}")
        print(f"  Start-End: {bs['start_sec']}s - {bs['end_sec']}s")