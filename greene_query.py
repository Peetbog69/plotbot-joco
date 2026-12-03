#!/usr/bin/env python3
"""
Greene County PlotBot Query Module — MO Survey Intelligence
===========================================================
Wire live ArcGIS REST endpoints to an address-to-report pipeline.

Greene County, MO endpoints (verified 8/10/2026):
  - Server: https://greenecountyassessor.org/arcgis/rest/services/
  - WKID: 102698 (NAD83 Missouri West, feet)
  - All layers are public, no token required

Key layers:
  - IasWorldParcel5A → parcels with PIN + geometry
  - 5ftContours2020 → 5ft contours (LIDAR 2020) 
  - IASWorldFloodplain → FEMA flood zones
  - IasWorldZoning4 → zoning districts
  - AllWaterways3 → waterways/streams
  - 2022BuildingOutlines → building footprints

Springfield geocoding:
  - https://maps.springfieldmo.gov/arcgis/rest/services/Locators/CompositeLocator/GeocodeServer
"""

import json
import time
import urllib.request
import urllib.parse
import sys
from typing import Optional, Any, List, Dict

# ── Constants ──────────────────────────────────────────────────────
BASE = "https://greenecountyassessor.org/arcgis/rest/services"
GEOCODE_BASE = "https://maps.springfieldmo.gov/arcgis/rest/services/Locators/CompositeLocator/GeocodeServer"
WKID = 102698  # NAD83 Missouri West (State Plane), feet

# Service endpoints - all public
SERVICES = {
    "parcels_assessor": f"{BASE}/IasWorldParcel5A/MapServer/0",
    "parcels_county": f"{BASE}/CountyParcelsNEW/MapServer/0", 
    "parcels_alt": f"{BASE}/ParcelPolygon2/MapServer/0",
    "contours_5ft_2020": f"{BASE}/5ftContours2020/MapServer/0",
    "contours_10ft_2020": f"{BASE}/10ftContours2020/MapServer/0",
    "contours_1ft_2020": f"{BASE}/1ftContours2020/MapServer/0",
    "contours_5ft_2011": f"{BASE}/5FtContours2011/MapServer/0",
    "contours_10ft_2011": f"{BASE}/10ftContours2011/MapServer/0",
    "contours_1ft_2011": f"{BASE}/1ftContours2011/MapServer/0",
    "floodplain": f"{BASE}/IASWorldFloodplain/MapServer/0",
    "zoning": f"{BASE}/IasWorldZoning4/MapServer/0",
    "waterways": f"{BASE}/AllWaterways3/MapServer/0",
    "buildings": f"{BASE}/2022BuildingOutlines/MapServer/0",
    "situs_addresses": f"{BASE}/SitusRM/MapServer/0",
    "boundaries": f"{BASE}/Boundaries2/MapServer/0",
}

# Field mappings for key layers
PARCEL_FIELDS = "PIN,OWNNUM,CLASS,LUC,OWN1,OWN2,ADRNO,ADRDIR,ADRSTR,ADRSUF,ADRSUF2"
CONTOUR_FIELDS = "Contour,Index"
FLOOD_FIELDS = "DFIRM_ID,FLD_ZONE,ZONE_SUBTY,SFHA_TF,STATIC_BFE,V_DATUM,DEPTH"
ZONING_FIELDS = "PLANZONE,PDNUM"
WATERWAY_FIELDS = "NAME"
BUILDING_FIELDS = "Year,Use,Units"


# ── HTTP Helpers ───────────────────────────────────────────────────

def _request(url: str, timeout: int = 15) -> dict:
    """GET a JSON endpoint, return parsed dict."""
    req = urllib.request.Request(url, headers={
        "User-Agent": "PlotBot-Greene/1.0 (MO Survey Intelligence)"
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _query_service(service_url: str, where: str = "1=1", 
                   out_fields: str = "*",
                   return_geometry: bool = True,
                   geometry: Optional[str] = None,
                   geometry_type: Optional[str] = None,
                   spatial_rel: str = "esriSpatialRelIntersects",
                   max_records: int = 1000,
                   timeout: int = 30) -> dict:
    """
    Query an ArcGIS MapServer layer.
    
    Args:
        service_url: Full MapServer layer URL (e.g., .../MapServer/0)
        where: WHERE clause for attribute query
        geometry: Geometry for spatial query (e.g., "x,y" or "xmin,ymin,xmax,ymax")
        geometry_type: Type of geometry (esriGeometryPoint, esriGeometryEnvelope)
        spatial_rel: Spatial relationship 
        max_records: Max features to return
    """
    params = {
        "where": where,
        "outFields": out_fields,
        "returnGeometry": "true" if return_geometry else "false",
        "outSR": str(WKID),
        "f": "json",
    }
    
    # Add spatial query params if provided
    if geometry and geometry_type:
        params["geometry"] = geometry
        params["geometryType"] = geometry_type
        params["spatialRel"] = spatial_rel
        params["inSR"] = str(WKID)
    
    # Note: Greene server is 10.41, doesn't support resultRecordCount pagination
    # Always use WHERE clauses or geometry intersection to narrow results
    # Don't add resultRecordCount parameter at all
    
    url = f"{service_url}/query?{urllib.parse.urlencode(params)}"
    return _request(url, timeout)


def _extract_features(data: dict) -> List[dict]:
    """Extract features from ArcGIS query response, including geometry."""
    features = []
    for feat in data.get("features", []):
        attrs = feat.get("attributes", {})
        geom = feat.get("geometry", {})
        
        # Combine attributes and geometry info
        feature_data = dict(attrs)
        if geom:
            feature_data["_geometry"] = geom
            # Add geometry type for convenience
            if "rings" in geom:
                feature_data["_geom_type"] = "polygon"
            elif "paths" in geom:
                feature_data["_geom_type"] = "polyline"
            elif "x" in geom and "y" in geom:
                feature_data["_geom_type"] = "point"
        
        features.append(feature_data)
    
    return features


# ── Geocoding ──────────────────────────────────────────────────────

def geocode(address: str, city: str = "Springfield") -> dict:
    """
    Geocode address using Springfield's composite locator.
    Returns best candidate with coordinates in WKID 102698.
    """
    params = {
        "Street": address,
        "City": city,
        "outSR": str(WKID),
        "f": "json",
        "maxLocations": "5"
    }
    url = f"{GEOCODE_BASE}/findAddressCandidates?{urllib.parse.urlencode(params)}"
    
    try:
        data = _request(url)
        candidates = data.get("candidates", [])
        
        if not candidates:
            return {"error": f"No geocode results for: {address} in {city}"}
        
        # Take the best candidate
        best = candidates[0]
        attrs = best.get("attributes", {})
        loc = best.get("location", {})
        extent = best.get("extent", {})
        
        return {
            "address": best.get("address", attrs.get("Match_addr", address)),
            "score": best.get("score", attrs.get("Score", 0)),
            "addr_type": attrs.get("Addr_type", ""),
            "x": loc.get("x"),
            "y": loc.get("y"), 
            "city": city,
            "extent_xmin": extent.get("xmin"),
            "extent_ymin": extent.get("ymin"),
            "extent_xmax": extent.get("xmax"),
            "extent_ymax": extent.get("ymax"),
            "candidates": candidates,  # Include all candidates for reference
            "_raw": attrs,
        }
    except Exception as e:
        return {"error": f"Geocoding failed: {str(e)}"}


def find_parcel_by_address(address: str, city: str = "Springfield") -> dict:
    """Find parcel by searching address fields directly in parcel layer."""
    # Extract street name from address for LIKE query
    import re
    street_match = re.search(r'\b([A-Za-z]+(?:\s+[A-Za-z]+)*)\s+(?:St|Street|Ave|Avenue|Rd|Road|Dr|Drive|Ln|Lane|Blvd|Boulevard|Way|Ct|Court)', address, re.IGNORECASE)
    
    if not street_match:
        return {"error": "Could not extract street name from address"}
    
    street_name = street_match.group(1).upper()
    where_clause = f"ADRSTR LIKE '%{street_name}%'"
    
    try:
        data = _query_service(
            SERVICES["parcels_assessor"],
            where=where_clause,
            out_fields=PARCEL_FIELDS,
            return_geometry=True,
            max_records=50
        )
        
        parcels = _extract_features(data)
        return {
            "parcels_found": len(parcels),
            "parcels": parcels[:10],  # Limit to first 10 for review
            "query": where_clause
        }
    except Exception as e:
        return {"error": f"Parcel search failed: {str(e)}"}


# ── Spatial Queries ────────────────────────────────────────────────

def query_parcels_at_point(x: float, y: float) -> dict:
    """Query parcel at specific coordinates."""
    try:
        data = _query_service(
            SERVICES["parcels_assessor"],
            geometry=f"{x},{y}",
            geometry_type="esriGeometryPoint",
            out_fields=PARCEL_FIELDS,
            return_geometry=True,
            max_records=5
        )
        
        parcels = _extract_features(data)
        return {
            "parcels_count": len(parcels),
            "parcels": parcels,
        }
    except Exception as e:
        return {"error": f"Parcel query failed: {str(e)}"}


def query_contours_in_extent(xmin: float, ymin: float, xmax: float, ymax: float) -> dict:
    """Query contours within bounding box (limited for performance)."""
    try:
        # Smaller extent to avoid too many contours
        extent_size = min(400, xmax - xmin, ymax - ymin)  # Limit to 400ft max
        cx = (xmin + xmax) / 2
        cy = (ymin + ymax) / 2
        buffer = extent_size / 2
        
        adj_xmin = cx - buffer
        adj_ymin = cy - buffer  
        adj_xmax = cx + buffer
        adj_ymax = cy + buffer
        
        # Query 10ft contours only (for performance)
        index_data = _query_service(
            SERVICES["contours_10ft_2020"],
            geometry=f"{adj_xmin},{adj_ymin},{adj_xmax},{adj_ymax}",
            geometry_type="esriGeometryEnvelope", 
            out_fields=CONTOUR_FIELDS,
            return_geometry=True,
            timeout=20
        )
        
        index_contours = _extract_features(index_data)
        
        return {
            "contours_5ft": [],  # Skip 5ft for now
            "contours_10ft_index": index_contours,
            "total_count": len(index_contours),
        }
    except Exception as e:
        return {"error": f"Contour query failed: {str(e)}"}


def query_flood_zone_at_point(x: float, y: float) -> dict:
    """Query FEMA flood zone at coordinates."""
    try:
        data = _query_service(
            SERVICES["floodplain"],
            geometry=f"{x},{y}",
            geometry_type="esriGeometryPoint",
            out_fields=FLOOD_FIELDS,
            return_geometry=True,
            max_records=5
        )
        
        zones = _extract_features(data)
        
        if not zones:
            return {
                "in_flood_zone": False,
                "flood_zones": [],
                "summary": "📍 **Not in FEMA flood zone** — outside mapped flood areas."
            }
        
        # Process flood zone data
        flood_info = []
        in_sfha = False
        
        for z in zones:
            zone_code = z.get("FLD_ZONE", "Unknown")
            sfha = z.get("SFHA_TF", "") == "T"
            if sfha:
                in_sfha = True
                
            flood_info.append({
                "zone": zone_code,
                "zone_subtype": z.get("ZONE_SUBTY", ""),
                "sfha": sfha,
                "static_bfe": z.get("STATIC_BFE"),
                "depth": z.get("DEPTH"),
                "v_datum": z.get("V_DATUM", ""),
                "dfirm_id": z.get("DFIRM_ID", ""),
                "geometry": z.get("_geometry")
            })
        
        summary = "🌊 **In SFHA flood zone**" if in_sfha else f"💧 **FEMA flood zone {flood_info[0]['zone']}** — verify SFHA status"
        
        return {
            "in_flood_zone": True,
            "flood_zones": flood_info,
            "sfha": in_sfha,
            "summary": summary,
        }
    except Exception as e:
        return {"error": f"Flood query failed: {str(e)}"}


def query_zoning_at_point(x: float, y: float) -> dict:
    """Query zoning at coordinates."""
    try:
        data = _query_service(
            SERVICES["zoning"],
            geometry=f"{x},{y}",
            geometry_type="esriGeometryPoint",
            out_fields=ZONING_FIELDS,
            return_geometry=True,
            max_records=3
        )
        
        zones = _extract_features(data)
        return {
            "zoning_count": len(zones),
            "zoning": zones,
        }
    except Exception as e:
        return {"error": f"Zoning query failed: {str(e)}"}


def query_waterways_in_extent(xmin: float, ymin: float, xmax: float, ymax: float) -> dict:
    """Query waterways within bounding box."""
    try:
        data = _query_service(
            SERVICES["waterways"],
            geometry=f"{xmin},{ymin},{xmax},{ymax}",
            geometry_type="esriGeometryEnvelope",
            out_fields=WATERWAY_FIELDS,
            return_geometry=True,
            max_records=50
        )
        
        waterways = _extract_features(data)
        return {
            "waterways_count": len(waterways),
            "waterways": waterways,
        }
    except Exception as e:
        return {"error": f"Waterway query failed: {str(e)}"}


def query_buildings_in_extent(xmin: float, ymin: float, xmax: float, ymax: float) -> dict:
    """Query building footprints within bounding box (limited for performance)."""
    try:
        # Limit extent to avoid too many buildings
        extent_size = min(300, xmax - xmin, ymax - ymin)  # 300ft max
        cx = (xmin + xmax) / 2
        cy = (ymin + ymax) / 2
        buffer = extent_size / 2
        
        data = _query_service(
            SERVICES["buildings"],
            geometry=f"{cx-buffer},{cy-buffer},{cx+buffer},{cy+buffer}",
            geometry_type="esriGeometryEnvelope",
            out_fields=BUILDING_FIELDS,
            return_geometry=True,
            timeout=15
        )
        
        buildings = _extract_features(data)
        return {
            "buildings_count": len(buildings),
            "buildings": buildings[:30],  # Limit to 30 buildings max
        }
    except Exception as e:
        return {"error": f"Building query failed: {str(e)}"}


# ── Main Report Generator ──────────────────────────────────────────

def generate_report(address: str, city: str = "Springfield") -> dict:
    """
    Run the full Greene County PlotBot pipeline: address → survey plat report.
    Returns structured dict with parcel geometry and all overlays.
    """
    t0 = time.time()
    
    print(f"🔍 Geocoding: {address}, {city}")
    geo = geocode(address, city)
    if "error" in geo:
        return geo
    
    x, y = geo["x"], geo["y"]
    print(f"   ✓ {geo['address']} (score: {geo['score']})")
    print(f"   📍 x={x:.2f}, y={y:.2f} (WKID {WKID})")
    
    # Find parcel at location
    print("🏠 Finding parcel...")
    parcel_data = query_parcels_at_point(x, y)
    
    # Define search extent - use parcel geometry if available, otherwise buffer around point
    if (parcel_data.get("parcels") and 
        parcel_data["parcels"][0].get("_geometry") and
        parcel_data["parcels"][0]["_geometry"].get("rings")):
        
        # Extract extent from parcel geometry
        rings = parcel_data["parcels"][0]["_geometry"]["rings"]
        all_coords = [coord for ring in rings for coord in ring]
        xs = [coord[0] for coord in all_coords]
        ys = [coord[1] for coord in all_coords]
        buffer = 100  # 100ft buffer around parcel
        extent = {
            "xmin": min(xs) - buffer,
            "ymin": min(ys) - buffer,
            "xmax": max(xs) + buffer,
            "ymax": max(ys) + buffer,
        }
        print(f"   ✓ Using parcel boundary + {buffer}ft buffer")
    else:
        # Use geocoded extent or default buffer
        if all(geo.get(k) for k in ["extent_xmin", "extent_ymin", "extent_xmax", "extent_ymax"]):
            extent = {
                "xmin": geo["extent_xmin"] - 50,
                "ymin": geo["extent_ymin"] - 50,
                "xmax": geo["extent_xmax"] + 50,
                "ymax": geo["extent_ymax"] + 50,
            }
        else:
            # 200ft square buffer around point
            extent = {
                "xmin": x - 100,
                "ymin": y - 100,
                "xmax": x + 100,
                "ymax": y + 100,
            }
        print(f"   ⚠ No parcel geometry, using {200}ft buffer around point")
    
    # Query all overlays within extent
    print("🌊 Flood zones...")
    flood = query_flood_zone_at_point(x, y)
    
    print("🏗️ Zoning...")
    zoning = query_zoning_at_point(x, y)
    
    print("📏 Contours...")
    contours = query_contours_in_extent(extent["xmin"], extent["ymin"], extent["xmax"], extent["ymax"])
    
    print("🌊 Waterways...")
    waterways = query_waterways_in_extent(extent["xmin"], extent["ymin"], extent["xmax"], extent["ymax"])
    
    print("🏢 Buildings...")
    buildings = query_buildings_in_extent(extent["xmin"], extent["ymin"], extent["xmax"], extent["ymax"])
    
    elapsed = time.time() - t0
    
    # Build comprehensive report
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "query_time_sec": round(elapsed, 2),
        "address_input": address,
        "city": city,
        "geocode": geo,
        "extent": extent,
        "parcel": parcel_data,
        "flood": flood,
        "zoning": zoning,
        "contours": contours,
        "waterways": waterways,
        "buildings": buildings,
        # Include service endpoints for reference
        "endpoints_used": {
            "geocoding": GEOCODE_BASE,
            "base_server": BASE,
            "wkid": WKID,
        }
    }
    
    return report


def format_report_text(report: dict) -> str:
    """Format report as human-readable markdown."""
    if "error" in report:
        return f"❌ **Error:** {report['error']}"
    
    geo = report["geocode"]
    parcel = report["parcel"]
    flood = report["flood"]
    zoning = report["zoning"]
    contours = report["contours"]
    waterways = report["waterways"]
    buildings = report["buildings"]
    
    lines = [
        "# 🏗️ Greene County PlotBot Report",
        "",
        f"**Generated:** {report['generated_at']}  ",
        f"**Query time:** {report['query_time_sec']}s  ",
        "",
        "---",
        "",
        "## 📍 Location",
        f"**Address:** {geo['address']}  ",
        f"**City:** {report['city']}, MO  ",
        f"**Match Score:** {geo['score']}/100 ({geo['addr_type']})  ",
        f"**Coordinates:** X={geo['x']:.1f}, Y={geo['y']:.1f} (MO State Plane West, ft)  ",
        "",
        "---",
    ]
    
    # Parcel info
    lines.extend(["## 🏠 Parcel Information"])
    if parcel.get("parcels"):
        p = parcel["parcels"][0]
        lines.extend([
            f"**PIN:** {p.get('PIN', 'N/A')}",
            f"**Owner:** {p.get('OWN1', 'N/A')} {p.get('OWN2', '')}",
            f"**Address:** {p.get('ADRNO', '')} {p.get('ADRDIR', '')} {p.get('ADRSTR', '')} {p.get('ADRSUF', '')}",
            f"**Land Use Code:** {p.get('LUC', 'N/A')}",
            f"**Property Class:** {p.get('CLASS', 'N/A')}",
        ])
        if p.get("_geometry"):
            geom_type = p.get("_geom_type", "unknown")
            lines.append(f"**Geometry:** {geom_type} (included in report)")
    else:
        lines.append("⚠ No parcel found at coordinates")
    
    # Flood
    lines.extend(["", "## 🌊 FEMA Flood Zone"])
    if "error" in flood:
        lines.append(f"⚠ {flood['error']}")
    else:
        lines.append(flood["summary"])
        for z in flood.get("flood_zones", []):
            lines.append(f"- **Zone {z['zone']}** ({z.get('zone_subtype', 'N/A')})")
            if z.get("static_bfe"):
                lines.append(f"  - Static BFE: {z['static_bfe']} ft")
    
    # Zoning
    lines.extend(["", "## 🏗️ Zoning"])
    if zoning.get("zoning"):
        for z in zoning["zoning"]:
            zone_name = z.get("PLANZONE", "Unknown")
            pd_num = z.get("PDNUM", "")
            lines.append(f"- **{zone_name}**" + (f" (PD #{pd_num})" if pd_num else ""))
    else:
        lines.append("No zoning data found")
    
    # Contours
    lines.extend(["", "## 📏 Topography"])
    if "error" in contours:
        lines.append(f"⚠ {contours['error']}")
    else:
        lines.append(f"**Contours found:** {contours['total_count']}")
        lines.append(f"- 5ft contours: {len(contours.get('contours_5ft', []))}")
        lines.append(f"- 10ft index contours: {len(contours.get('contours_10ft_index', []))}")
    
    # Waterways
    lines.extend(["", "## 🌊 Water Features"])
    if waterways.get("waterways"):
        lines.append(f"**{waterways['waterways_count']} waterway(s) nearby:**")
        for w in waterways["waterways"][:5]:
            name = w.get("NAME", "Unnamed")
            lines.append(f"- {name}")
    else:
        lines.append("No waterways found in area")
    
    # Buildings
    lines.extend(["", "## 🏢 Buildings"])
    if buildings.get("buildings"):
        lines.append(f"**{buildings['buildings_count']} building(s) in area:**")
        for b in buildings["buildings"][:10]:
            year = b.get("Year", "Unknown year")
            use = b.get("Use", "Unknown use")
            units = b.get("Units", "")
            desc = f"{use} ({year})"
            if units:
                desc += f", {units} units"
            lines.append(f"- {desc}")
    else:
        lines.append("No buildings found in area")
    
    lines.extend([
        "",
        "---",
        f"*Report generated by Greene County PlotBot — {report['query_time_sec']}s*"
    ])
    
    return "\n".join(lines)


# ── CLI ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python greene_query.py '<address>' [city]")
        print("Example: python greene_query.py '1420 W Commercial St' Springfield")
        sys.exit(1)
    
    address = sys.argv[1]
    city = sys.argv[2] if len(sys.argv) > 2 else "Springfield"
    
    report = generate_report(address, city)
    print("\n" + "=" * 60)
    print(format_report_text(report))
    
    # Save JSON
    json_path = f"/tmp/greene_{address.replace(' ', '_')[:30]}.json"
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(f"\n📄 JSON saved: {json_path}")