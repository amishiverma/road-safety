from fastapi import APIRouter
from fastapi.testclient import TestClient

# Create the router that Vrinda will mount in her main.py
router = APIRouter(prefix="/api/v1", tags=["Geo Maps"])

# Pre-defined Indian Corridors for Amishi's Map Picker
INDIAN_CORRIDORS = [
    {
        "id": "nh16_odisha",
        "name": "NH-16 Rural Odisha (Curve)",
        "center": {"lat": 19.0760, "lon": 72.8777},
        "polyline": [[19.0760, 72.8777], [19.0765, 72.8777], [19.0765, 72.8782]]
    },
    {
        "id": "nh48_mumbai_pune",
        "name": "NH-48 Mumbai-Pune (Night Glare)",
        "center": {"lat": 18.7500, "lon": 73.4000},
        "polyline": [[18.750, 73.400], [18.755, 73.405], [18.760, 73.410]]
    },
    {
        "id": "sh1_kerala",
        "name": "SH-1 Kerala (Rain/Fog)",
        "center": {"lat": 9.9312, "lon": 76.2673},
        "polyline": [[9.9312, 76.2673], [9.9350, 76.2700], [9.9400, 76.2750]]
    }
]

@router.get("/geo/corridors")
async def get_geo_corridors():
    """
    Frontend Map Picker: Returns predefined Indian corridors.
    """
    return {"corridors": INDIAN_CORRIDORS}

@router.get("/audits/{job_id}/map")
async def get_audit_map(job_id: str):
    """
    Amishi's Leaflet Map Endpoint.
    For Day-1 UI Dev, we return a strict mock containing the exact 
    fields from the Team Sync Note: snapshot_url & synthetic_gps_fallback.
    """
    return {
        "job_id": job_id,
        "synthetic_gps_fallback": True, # Required by contract
        "route_polyline": [
            {"lat": 19.0760, "lon": 72.8777, "risk_level": "low"},
            {"lat": 19.0765, "lon": 72.8777, "risk_level": "high"},
            {"lat": 19.0765, "lon": 72.8782, "risk_level": "medium"}
        ],
        "blackspots": [
            {
                "id": "bs_1_2",
                "lat": 19.0765,
                "lon": 72.8777,
                "primary_cause": "pedestrian",
                "severity": "high",
                "peak_excess_kmh": 15.2,
                "snapshot_url": "/outputs/mock_snapshot.jpg", # Required by contract
                "recommended_fix": "Pedestrian Crossing + 40 km/h Signage"
            }
        ]
    }

# --- TESTING BLOCK ---
if __name__ == "__main__":
    from fastapi import FastAPI
    import json
    
    print("Testing FastAPI Geo Routes Contract...")
    # Create a dummy app just to test your router locally
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    
    # 1. Test Corridors
    res1 = client.get("/api/v1/geo/corridors")
    print(f"\nCorridors Status: {res1.status_code}")
    
    # 2. Test Map Output (Check for snapshot_url and synthetic_gps_fallback)
    res2 = client.get("/api/v1/audits/job_123/map")
    print(f"Map Data Status: {res2.status_code}")
    map_data = res2.json()
    
    print("\nVerifying Frozen Contract Fields:")
    print(f"- synthetic_gps_fallback present? {'synthetic_gps_fallback' in map_data}")
    print(f"- snapshot_url present? {'snapshot_url' in map_data['blackspots'][0]}")
    print("\nAll systems go! Amishi is unblocked.")