#!/usr/bin/env python3
"""
PlotBot Query Module — JoCo ALTA Survey Intelligence
=====================================================
Wire live ArcGIS REST endpoints to an address-to-report pipeline.

Public endpoints (no login):
  - CountyGeocode    → address → lat/lon + parcel metadata
  - FreeData2/134    → FEMA flood zone polygons
  - FreeData2/131    → Base Flood Elevation lines  
  - FreeData2/111    → Soils (SSURGO)
  - FreeData2/236    → Survey Monuments
  - FreeData2/237    → Section Corners
  - FreeData2/245-246 → PLSS Sections / Quarter Sections
  - FreeData2/112-113 → Watersheds

AIMS-login required (not yet wired):
  - Parcels, Zoning, Landuse, Address Points, Building Footprints
  - Imagery, CUE data
"""

import json
import time
import urllib.request
import urllib.parse
import sys
from typing import Optional, Any

# ── Constants ──────────────────────────────────────────────────────
BASE = "https://maps.jocogov.org/arcgis/rest/services"
FREEDATA = f"{BASE}/FreeData2/MapServer"
GEOCODE = f"{BASE}/CountyGeocode/GeocodeServer"
WKID = 3419  # NAD 1983 StatePlane Kansas North FIPS 1501 (US Feet)
# 2024 SB 424 (Ch. 12) requires a coordinate reference on a plat to state
# name + year + zone.  3419 is what every ArcGIS call here is made in.
CRS_DESCRIPTOR = ("Kansas State Plane Coordinate System, North Zone (FIPS 1501), "
                  "NAD83, U.S. Survey Feet \u2014 WKID/EPSG 3419")

# Key layer IDs (public)
LAYERS = {
    "flood_zones":   134,  # NFHL Floodplains - FEMA (polygon)
    "flood_bfe":     131,  # NFHL BaseFloodElev lines
    "flood_panels":  135,  # NFHL Panels - FEMA
    "flood_lomr":    133,  # NFHL LOMR (poly)
    "soils":         111,  # SSURGO Soils (polygon)
    "monuments":     236,  # Survey Monuments (point)
    "section_corners": 237,  # Section Corners (point)
    "plss_sections": 245,  # PLSS Sections (polygon)
    "plss_quarters": 246,  # PLSS Quarter Sections (polygon)
    "watersheds":    112,  # Watersheds (polygon)
    "sub_watersheds": 113,  # Sub-Watersheds (polygon)
    "streams":       105,  # Streams (polyline)
    "lakes":         110,  # Lakes (polygon)
    "sewer_areas":   29,   # Sewer Service Areas (polygon)
    "water_districts": 32,  # Water Districts (polygon)
    "electric_areas": 26,  # Electric Service Areas (polygon)
    "gas_areas":     28,   # Gas Service Areas (polygon)
    "flood_zones_extra": 134,  # alias
}

# ── Boundary sources ───────────────────────────────────────────────
# Parcels / zoning / landuse are AIMS-login gated (SECURED_LAYERS below), so no
# public parcel polygon exists to draw from.  The boundary chain below lists,
# in order of preference, the PUBLIC polygon layers that can legally and
# geometrically stand in for the tract being platted.  Each is queried with
# returnGeometry=true and keeps its rings.
#
#   * plss_quarter  - PLSS Quarter Sections (layer 246).  An aliquot part of a
#                     section: the class of boundary KSLS Minimum Standards
#                     §II requires a POB to sit on in an unplatted area.
#   * plss_section  - PLSS Sections (layer 245).  Fallback.
#   * census_block  - Census Block (Districts/28).  Smallest containing public
#                     polygon, useful in dense urban areas; NOT a legal boundary
#                     and is flagged as such wherever it is used.
#
# Supply `--boundary-file` (a GeoJSON ring or CSV of x,y in WKID 3419) to
# override the chain with real parcel/survey geometry when the client has it.
BOUNDARY_SOURCES = [
    {"key": "plss_quarter", "service": "freedata", "layer": 246, "legal": True,
     "label": "PLSS Quarter Section (Public layer 246)"},
    {"key": "plss_section", "service": "freedata", "layer": 245, "legal": True,
     "label": "PLSS Section (Public layer 245)"},
    {"key": "census_block", "service": "districts", "layer": 28, "legal": False,
     "label": "Census Block (Public, Districts/28) \u2014 NOT a legal boundary"},
]
DISTRICTS = f"{BASE}/Districts/MapServer"

# AIMS-login-required layers (future)
SECURED_LAYERS = {
    "parcels":       "AIMS Parcels (requires myAIMS login)",
    "zoning":        "AIMS Zoning (requires myAIMS login)",
    "landuse":       "AIMS Landuse (requires myAIMS login)",
    "address_points": "AIMS Address Points (requires myAIMS login)",
    "building_footprints": "AIMS Building Footprints (requires myAIMS login)",
    "imagery":       "AIMS Imagery (requires myAIMS login)",
    "cue_data":      "AIMS CUE data (requires myAIMS login)",
}


# ── HTTP Helpers ───────────────────────────────────────────────────

def _request(url: str, timeout: int = 15) -> dict:
    """GET a JSON endpoint, return parsed dict."""
    req = urllib.request.Request(url, headers={
        "User-Agent": "PlotBot/1.0 (ALTA Survey Intelligence; +hermes-agent)"
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _layer_url(layer_id: int, service: str = "freedata") -> str:
    root = DISTRICTS if service == "districts" else FREEDATA
    return f"{root}/{layer_id}/query"


def _query_layer(layer_id: int, x: float, y: float,
                 out_fields: str = "*",
                 where: str = "1=1",
                 buffer: Optional[int] = None,
                 max_records: int = 10,
                 return_geometry: bool = True,
                 service: str = "freedata") -> dict:
    """
    Spatial query a layer at point (x,y) in WKID 3419.

    GEOMETRY IS PRESERVED.  Earlier revisions of this module hard-coded
    `returnGeometry=false`, which made it impossible to draw a boundary, close a
    plat, or write a metes-and-bounds description.  Every call now asks ArcGIS
    for geometry in outSR=3419 and returns it alongside the attributes.
    """
    params = {
        "geometry": f"{x},{y}",
        "geometryType": "esriGeometryPoint",
        "inSR": str(WKID),
        "outSR": str(WKID),
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": out_fields,
        "returnGeometry": "true" if return_geometry else "false",
        "returnZ": "false",
        "returnM": "false",
        "f": "pjson",
        "where": where,
        "resultRecordCount": str(max_records),
    }
    if buffer:
        params["distance"] = str(buffer)
        params["units"] = "esriSRUnit_Foot"
    url = f"{_layer_url(layer_id, service)}?{urllib.parse.urlencode(params)}"
    return _request(url)


def _query_layer_buffer(layer_id: int, x: float, y: float,
                        distance: int = 528,  # default 528 ft = ~1/10 mile
                        out_fields: str = "*",
                        max_records: int = 20,
                        return_geometry: bool = True) -> dict:
    """Spatial query with a buffer (in feet).  Geometry preserved."""
    return _query_layer(layer_id, x, y, out_fields=out_fields,
                        buffer=distance, max_records=max_records,
                        return_geometry=return_geometry)


# ── Geocoding ──────────────────────────────────────────────────────

def geocode(address: str) -> dict:
    """
    Geocode a single-line address. Returns best candidate with:
      - location: {x, y} in StatePlane feet
      - match_addr, score, addr_type
      - City, Postal, Subregion (county)
    """
    params = {
        "SingleLine": address,
        "outFields": "*",
        "f": "pjson",
        "maxLocations": "3",
    }
    url = f"{GEOCODE}/findAddressCandidates?{urllib.parse.urlencode(params)}"
    data = _request(url)
    
    candidates = data.get("candidates", [])
    if not candidates:
        return {"error": f"No geocode results for: {address}"}
    
    best = candidates[0]
    attrs = best.get("attributes", {})
    loc = best.get("location", {})
    
    return {
        "address": attrs.get("Match_addr", ""),
        "score": attrs.get("Score", 0),
        "addr_type": attrs.get("Addr_type", ""),
        "x": loc.get("x"),
        "y": loc.get("y"),
        "city": attrs.get("City", ""),
        "zip": attrs.get("Postal", ""),
        "county": attrs.get("Subregion", ""),
        "state": attrs.get("Region", ""),
        "street": attrs.get("StAddr", ""),
        "extent_xmin": best.get("extent", {}).get("xmin"),
        "extent_ymin": best.get("extent", {}).get("ymin"),
        "extent_xmax": best.get("extent", {}).get("xmax"),
        "extent_ymax": best.get("extent", {}).get("ymax"),
        "_raw": attrs,
    }


# ── Feature Queries ────────────────────────────────────────────────

def _extract_features(data: dict) -> list[dict]:
    """
    Extract ATTRIBUTE dicts from an ArcGIS query response.

    Kept for callers that only want attributes.  Callers that need to draw or
    close a boundary must use `_extract_geo_features()` (or `query_boundary()`),
    which preserves the `geometry` member next to the attributes.
    """
    features = []
    for feat in data.get("features", []):
        attrs = feat.get("attributes", {})
        if attrs:
            features.append(attrs)
    return features


# ── Geometry-preserving feature extraction (the core fix) ──────────

def _geom_rings(feat: dict) -> list[list[list[float]]]:
    """Pull polygon rings (or a 1-point path list for points) off a feature."""
    geom = feat.get("geometry") or {}
    rings = geom.get("rings")
    if rings:
        return [[[float(v) for v in pt[:2]] for pt in ring] for ring in rings]
    paths = geom.get("paths")
    if paths:
        return [[[float(v) for v in pt[:2]] for pt in path] for path in paths]
    x, y = geom.get("x"), geom.get("y")
    if x is not None and y is not None:
        return [[[float(x), float(y)]]]
    return []


def _extract_geo_features(data: dict) -> list[dict]:
    """
    Extract features preserving GEOMETRY alongside ATTRIBUTES.

    Returns a list of:
        {"attributes": {...}, "rings": [[[x, y], ...], ...],
         "geometry_type": "polygon"|"polyline"|"point", "point": (x, y) | None}

    This is the port of the Greene County fork's `_extract_features()` pattern:
    the JoCo original threw geometry away (`returnGeometry: false`), so nothing
    downstream could draw, close, or describe a boundary.
    """
    out: list[dict] = []
    for feat in data.get("features", []):
        attrs = feat.get("attributes", {}) or {}
        geom = feat.get("geometry") or {}
        if geom.get("rings"):
            gtype = "polygon"
        elif geom.get("paths"):
            gtype = "polyline"
        else:
            gtype = "point"
        rings = _geom_rings(feat)
        pt = None
        if gtype == "point" and rings and rings[0]:
            pt = (rings[0][0][0], rings[0][0][1])
        out.append({
            "attributes": attrs,
            "rings": rings,
            "geometry_type": gtype,
            "point": pt,
        })
    return out


def _feature_area(rec: dict) -> float:
    """Absolute area in sq ft of the largest ring in a polygon record."""
    best = 0.0
    for ring in rec.get("rings", []):
        n = len(ring)
        if n < 3:
            continue
        s = 0.0
        for i in range(n):
            x1, y1 = ring[i][0], ring[i][1]
            x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
            s += x1 * y2 - x2 * y1
        best = max(best, abs(s) / 2.0)
    return best


def query_boundary(x: float, y: float,
                   preference: Optional[list[str]] = None) -> dict:
    """
    Query the public boundary-source chain and return the containing polygon
    WITH ITS GEOMETRY.

    Returns:
        {
          "found": bool,
          "source_key": str, "source_label": str, "layer": int, "service": str,
          "legal_boundary": bool,
          "rings": [[[x, y], ...], ...],   # outer ring first, in WKID 3419
          "outer_ring": [[x, y], ...],
          "attributes": {...},
          "area_sq_ft": float, "area_acres": float,
          "attempts": [ {key, ok, n_features, error} ],
          "note": str,
        }
    """
    keys = preference or [s["key"] for s in BOUNDARY_SOURCES]
    attempts = []
    for src in BOUNDARY_SOURCES:
        if src["key"] not in keys:
            continue
        try:
            data = _query_layer(src["layer"], x, y, max_records=5,
                                service=src["service"])
        except Exception as exc:  # network / service error — record, don't crash
            attempts.append({"key": src["key"], "ok": False, "n_features": 0,
                             "error": f"{type(exc).__name__}: {exc}"})
            continue
        if "error" in data:
            attempts.append({"key": src["key"], "ok": False, "n_features": 0,
                             "error": str(data["error"])[:200]})
            continue
        recs = _extract_geo_features(data)
        polys = [r for r in recs if r["geometry_type"] == "polygon" and r["rings"]]
        # smallest containing polygon (rings are nested; outer ring is the
        # largest-area ring of the record)
        polys.sort(key=_feature_area)
        if not polys:
            attempts.append({"key": src["key"], "ok": False,
                             "n_features": len(recs), "error": "no polygon geometry"})
            continue
        rec = polys[0]
        outer = max(rec["rings"], key=lambda r: _ring_area(r))
        attempts.append({"key": src["key"], "ok": True,
                         "n_features": len(recs), "error": None})
        return {
            "found": True,
            "source_key": src["key"],
            "source_label": src["label"],
            "layer": src["layer"],
            "service": src["service"],
            "legal_boundary": src["legal"],
            "rings": rec["rings"],
            "outer_ring": outer,
            "attributes": rec["attributes"],
            "area_sq_ft": _ring_area(outer),
            "area_acres": _ring_area(outer) / 43560.0,
            "attempts": attempts,
            "note": ("Public ArcGIS boundary used as the plat exterior. "
                     "Parcel-level geometry is AIMS-login gated; replace via "
                     "--boundary-file with the recorded parcel/survey boundary "
                     "before the plat is filed."),
        }
    return {"found": False, "rings": [], "outer_ring": [], "attributes": {},
            "attempts": attempts,
            "note": "No public boundary polygon contained this point. "
                    "Supply --boundary-file with the parcel/survey boundary."}


def _ring_area(ring: list[list[float]]) -> float:
    n = len(ring)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def query_flood_zone(x: float, y: float) -> dict:
    """
    Query FEMA NFHL flood zone at point.
    Returns flood zone designation, SFHA status, BFE, and zone description.
    """
    data = _query_layer(LAYERS["flood_zones"], x, y, max_records=3)
    features = _extract_features(data)
    
    if not features:
        return {
            "in_flood_zone": False,
            "flood_zones": [],
            "sfha": False,
            "summary": "📍 **Not in FEMA flood zone** — outside the 1% annual chance floodplain."
        }
    
    zones = []
    in_sfha = False
    for f in features:
        zone = f.get("Fld_Zone", "Unknown")
        sfha = f.get("sfha_TF", "") == "T"
        if sfha:
            in_sfha = True
        zones.append({
            "zone": zone,
            "zone_desc": f.get("ZoneDesc", ""),
            "sfha": sfha,
            "sfha_desc": f.get("SFHADesc", ""),
            "static_bfe": f.get("Static_BFE"),
            "depth": f.get("Depth"),
            "zone_subtype": f.get("Zone_subty", ""),
            "dfirm_id": f.get("Dfirm_ID", ""),
        })
    
    summary = "🌊 **In FEMA flood zone**" if in_sfha else "💧 **FEMA flood zone area** — verify SFHA status"
    if zones and not in_sfha:
        summary = f"💧 **FEMA flood zone {zones[0]['zone']}** — not in SFHA (check local regulations)"
    
    return {
        "in_flood_zone": True,
        "flood_zones": zones,
        "sfha": in_sfha,
        "summary": summary,
    }


def query_bfe(x: float, y: float) -> dict:
    """Query Base Flood Elevation lines near point."""
    data = _query_layer_buffer(LAYERS["flood_bfe"], x, y, distance=200)
    features = _extract_features(data)
    
    elevations = []
    for f in features:
        elevations.append({
            "elevation": f.get("ELEV"),
            "bfe_line_id": f.get("BFE_LN_ID", ""),
            "len_unit": f.get("LEN_UNIT", ""),
            "datum": f.get("V_DATUM", ""),
        })
    
    return {"bfe_lines": elevations, "count": len(elevations)}


def query_soils(x: float, y: float) -> dict:
    """Query SSURGO soils at point."""
    data = _query_layer(LAYERS["soils"], x, y, max_records=5)
    features = _extract_features(data)
    
    # Soils layer fields vary — return raw attrs for now
    soil_types = []
    for f in features:
        soil_types.append({k: v for k, v in f.items() if v is not None})
    
    return {"soils": soil_types, "count": len(soil_types)}


def query_monuments(x: float, y: float, radius_ft: int = 1320) -> dict:
    """Query survey monuments within radius (default 1/4 mile = 1320 ft).

    Geometry preserved: each monument keeps its point coordinate so it can be
    plotted on the plat (JoCo checklist item 17) and described in the legend.
    """
    data = _query_layer_buffer(LAYERS["monuments"], x, y, distance=radius_ft, max_records=50)
    recs = _extract_geo_features(data)

    monuments = []
    for rec in recs:
        attrs = {k: v for k, v in rec["attributes"].items() if v is not None}
        px, py = rec["point"] if rec["point"] else (None, None)
        if px is None:
            px, py = attrs.get("Easting"), attrs.get("Northing")
        n = dict(attrs)
        n["x"], n["y"] = px, py
        n["description"] = _monument_description(attrs)
        monuments.append(n)

    return {"monuments": monuments, "count": len(monuments), "radius_ft": radius_ft}


def query_section_corners(x: float, y: float, radius_ft: int = 2640) -> dict:
    """Query section corners within radius (default 1/2 mile). Geometry preserved."""
    data = _query_layer_buffer(LAYERS["section_corners"], x, y, distance=radius_ft, max_records=25)
    recs = _extract_geo_features(data)

    corners = []
    for rec in recs:
        attrs = {k: v for k, v in rec["attributes"].items() if v is not None}
        px, py = rec["point"] if rec["point"] else (None, None)
        if px is None:
            px, py = attrs.get("Easting"), attrs.get("Northing")
        n = dict(attrs)
        n["x"], n["y"] = px, py
        n["description"] = _monument_description(attrs)
        corners.append(n)

    return {"section_corners": corners, "count": len(corners), "radius_ft": radius_ft}


def _monument_description(attrs: dict) -> str:
    """Human description of a monument from the 236/237 attribute set."""
    parts = []
    coord = attrs.get("Coordinate") or attrs.get("Point_Name")
    if coord:
        parts.append(str(coord))
    if attrs.get("Type_"):
        parts.append(f"type: {attrs['Type_']}")
    md = attrs.get("Monument_D")
    if md:
        parts.append(str(md))
    status = attrs.get("Status") or attrs.get("Verified")
    if status:
        parts.append(f"status: {status}")
    if attrs.get("Company_SE"):
        parts.append(f"set by: {attrs['Company_SE']}")
    return " \u2014 ".join(parts) if parts else "undescribed monument"


def query_plss(x: float, y: float) -> dict:
    """
    Query PLSS Section and Quarter Section at point.  Geometry preserved.

    FIELD-MAPPING FIX: the original mapped `township` from the `Twp` field,
    which is NOT the township.  `Twp` holds a map-series / map-book letter
    (observed value: "J"), so the report printed "Township: J".  The real
    call is carried by:
        PlsTwp    - "T13S"      (township, PLSS notation)
        PlsRng    - "R23E"      (range, PLSS notation)
        PlsTwpNum - 13          (numeric township, south)
        PlsRngNum - 23          (numeric range, east)
        STR       - "35-13-23"  (section-township-range)
        TRS       - "13-23-35"
        TRSQ      - "13-23-35NE"  (quarters only)
        Quarter / NSHalf / EWHalf / MapQtr (quarters)
    """
    section_data = _query_layer(LAYERS["plss_sections"], x, y, max_records=3)
    quarter_data = _query_layer(LAYERS["plss_quarters"], x, y, max_records=3)

    sections_raw = _extract_geo_features(section_data)
    quarters_raw = _extract_geo_features(quarter_data)

    result = {"sections": [], "quarters": [],
              "legal_call": "", "str": "", "crs": CRS_DESCRIPTOR}

    for rec in sections_raw:
        s = rec["attributes"]
        result["sections"].append({
            "section": s.get("Sec"),
            "township": s.get("PlsTwp"),          # FIXED: was s.get("Twp")
            "range": s.get("PlsRng"),             # already PlsRng, keep
            "township_num": s.get("PlsTwpNum"),
            "range_num": s.get("PlsRngNum"),
            "str": s.get("STR", ""),
            "trs": s.get("TRS", ""),
            "pls_twp_rng": s.get("PlsTwpRng", ""),
            "map_series": s.get("Twp"),           # the old bogus value, kept for reference
            "mapno": s.get("Mapno", ""),
            "area_sq_ft": s.get("AreaCSqFt"),
            "perimeter_ft": s.get("PerimFt"),
            "rings": rec["rings"],
        })
    for rec in quarters_raw:
        q = rec["attributes"]
        result["quarters"].append({
            "str": q.get("STR", ""),
            "strq": q.get("STRQ", ""),
            "trsq": q.get("TRSQ", ""),
            "quarter": q.get("Quarter"),
            "ns_half": q.get("NSHalf"),
            "ew_half": q.get("EWHalf"),
            "map_qtr": q.get("MapQtr", ""),
            "qq": q.get("Quarter") or q.get("MapQtr"),
            "township": q.get("PlsTwp"),
            "range": q.get("PlsRng"),
            "map_series": q.get("Twp"),
            "mapno": q.get("Mapno", ""),
            "area_sq_ft": q.get("AreaCSqFt"),
            "rings": rec["rings"],
        })

    if result["sections"]:
        s = result["sections"][0]
        result["str"] = s.get("str", "")
        sec = s.get("section")
        twp = s.get("township")
        rng = s.get("range")
        if sec and twp and rng:
            result["legal_call"] = f"Section {sec}, Township {twp[1:] if twp.startswith('T') else twp}, Range {rng[1:] if rng.startswith('R') else rng}"
        elif s.get("str"):
            result["legal_call"] = s["str"]

    return result


def query_watershed(x: float, y: float) -> dict:
    """Query watershed and sub-watershed at point."""
    ws_data = _query_layer(LAYERS["watersheds"], x, y, max_records=1)
    sub_data = _query_layer(LAYERS["sub_watersheds"], x, y, max_records=1)
    
    result = {
        "watersheds": _extract_features(ws_data),
        "sub_watersheds": _extract_features(sub_data),
    }
    return result


def query_utilities(x: float, y: float) -> dict:
    """Query utility service areas at point."""
    result = {}
    for name, lid in [
        ("sewer", LAYERS["sewer_areas"]),
        ("water", LAYERS["water_districts"]),
        ("electric", LAYERS["electric_areas"]),
        ("gas", LAYERS["gas_areas"]),
    ]:
        try:
            data = _query_layer(lid, x, y, max_records=1)
            result[name] = _extract_features(data)
        except Exception:
            result[name] = []
    
    return result


# ── ALTA Report Generator ──────────────────────────────────────────

def generate_report(address: str) -> dict:
    """
    Run the full PlotBot pipeline: address → ALTA readiness report.
    Returns a structured dict suitable for dashboard rendering.
    """
    t0 = time.time()
    
    print(f"🔍 Geocoding: {address}")
    geo = geocode(address)
    if "error" in geo:
        return geo
    
    x, y = geo["x"], geo["y"]
    print(f"   ✓ {geo['address']} (score: {geo['score']})")
    print(f"   📍 x={x:.2f}, y={y:.2f} (WKID {WKID})")
    
    # Run all queries
    queries = {}
    
    print("🌊 Flood zone...")
    queries["flood"] = query_flood_zone(x, y)
    queries["bfe"] = query_bfe(x, y)
    
    print("🌱 Soils...")
    queries["soils"] = query_soils(x, y)
    
    print("📍 Monuments...")
    queries["monuments"] = query_monuments(x, y)
    queries["corners"] = query_section_corners(x, y)
    
    print("📐 PLSS...")
    queries["plss"] = query_plss(x, y)
    
    print("💧 Watershed...")
    queries["watershed"] = query_watershed(x, y)
    
    print("⚡ Utilities...")
    queries["utilities"] = query_utilities(x, y)
    
    elapsed = time.time() - t0
    
    # Build report
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "query_time_sec": round(elapsed, 2),
        "address_input": address,
        "geocode": geo,
        "flood": queries["flood"],
        "bfe": queries["bfe"],
        "soils": queries["soils"],
        "monuments": queries["monuments"],
        "section_corners": queries["corners"],
        "plss": queries["plss"],
        "watershed": queries["watershed"],
        "utilities": queries["utilities"],
        # Placeholder for secured layers
        "secured_layers_note": "Parcels, Zoning, Landuse, and Address Points require AIMS login. See SECURED_LAYERS dict for endpoints.",
        "secured_available": list(SECURED_LAYERS.keys()),
    }
    
    return report


def format_report_text(report: dict) -> str:
    """Format report as human-readable markdown."""
    if "error" in report:
        return f"❌ **Error:** {report['error']}"
    
    geo = report["geocode"]
    flood = report["flood"]
    monuments = report["monuments"]
    corners = report["section_corners"]
    soils = report["soils"]
    plss = report["plss"]
    utilities = report["utilities"]
    watershed = report["watershed"]
    bfe = report["bfe"]
    
    lines = [
        "# 🏗️ PlotBot ALTA Readiness Report",
        "",
        f"**Generated:** {report['generated_at']}  ",
        f"**Query time:** {report['query_time_sec']}s  ",
        "",
        "---",
        "",
        "## 📍 Location",
        f"**Address:** {geo['address']}  ",
        f"**City:** {geo['city']}, {geo['state']} {geo['zip']}  ",
        f"**County:** {geo['county']}  ",
        f"**Match Score:** {geo['score']}/100 ({geo['addr_type']})  ",
        f"**Coordinates:** X={geo['x']:.1f}, Y={geo['y']:.1f} (StatePlane KS North, ft)  ",
        "",
        "---",
    ]
    
    # Flood
    lines.extend([
        "## 🌊 FEMA Flood Zone",
        flood["summary"],
        "",
    ])
    for z in flood.get("flood_zones", []):
        lines.append(f"- **Zone {z['zone']}** — {z['zone_desc']}")
        if z.get("static_bfe"):
            lines.append(f"  - Static BFE: {z['static_bfe']} ft")
        if z.get("depth"):
            lines.append(f"  - Depth: {z['depth']} ft")
    
    # BFE
    if bfe.get("bfe_lines"):
        lines.append(f"\n**Base Flood Elevations nearby:** {bfe['count']} line(s)")
        for b in bfe["bfe_lines"]:
            lines.append(f"- BFE Line `{b['bfe_line_id']}`: {b['elevation']} ft ({b['datum']})")
    
    # PLSS
    lines.extend(["", "## 📐 PLSS / Legal Description"])
    if plss["sections"]:
        s = plss["sections"][0]
        lines.append(f"- **Section:** {s.get('section', '?')}")
        lines.append(f"- **Township:** {s.get('township', '?')}")
        lines.append(f"- **Range:** {s.get('range', '?')}")
        if s.get("pls_twp_rng"):
            lines.append(f"- **T-R-S:** {s['pls_twp_rng']}")
    if plss["quarters"]:
        q = plss["quarters"][0]
        if q.get("qq"):
            lines.append(f"- **Quarter Section:** {q['qq']}")
    
    # Soils
    lines.extend(["", "## 🌱 Soils (SSURGO)"])
    if soils["soils"]:
        lines.append(f"{soils['count']} soil type(s) at this location:")
        for s in soils["soils"]:
            name = (s.get("muname") or s.get("compname") or s.get("MUSYM") 
                    or s.get("MUSYM_NAME") or s.get("Mapunit_name")
                    or ", ".join(f"{k}={v}" for k, v in list(s.items())[:2]))
            lines.append(f"- {name}")
    else:
        lines.append("No soil data returned for this location.")
    
    # Monuments
    lines.extend(["", "## 📍 Survey Monuments & Section Corners"])
    lines.append(f"**Monuments** within {monuments['radius_ft']} ft: {monuments['count']}")
    for m in monuments["monuments"][:5]:
        pt_name = m.get("Point_Name") or m.get("NAME") or ""
        coord = m.get("Coordinate", "")
        mtype = m.get("Type_", "")
        desc = m.get("Monument_D", "")
        label = f"{pt_name} ({coord})" if pt_name else coord or str(list(m.values())[:2])
        if mtype:
            label += f" [{mtype}]"
        lines.append(f"- {label}")
    
    lines.append(f"\n**Section Corners** within {corners['radius_ft']} ft: {corners['count']}")
    for c in corners["section_corners"][:5]:
        coord = c.get("Coordinate", "")
        desc = c.get("Monument_D", "")
        label = coord
        if desc:
            label += f" — {desc}"
        lines.append(f"- {label}")
    
    # Watershed
    lines.extend(["", "## 💧 Watershed"])
    if watershed["watersheds"]:
        ws = watershed["watersheds"][0]
        ws_name = (ws.get("NAME") or ws.get("WATERSHED_NAME") 
                   or ws.get("WSHED_NAME") or "Unknown")
        ws_acres = ws.get("ACRES") or ws.get("AREA_SQ_MI")
        label = ws_name
        if ws_acres:
            label += f" ({ws_acres} acres)" if isinstance(ws_acres, (int, float)) and ws_acres > 100 else f" ({ws_acres} sq mi)"
        lines.append(f"- **Watershed:** {label}")
    if watershed["sub_watersheds"]:
        sw = watershed["sub_watersheds"][0]
        sw_name = (sw.get("WSHED_COMP") or sw.get("SUB_WSHED_ID") 
                   or sw.get("NAME") or "Unknown")
        lines.append(f"- **Sub-Watershed:** {sw_name}")
    
    # Utilities
    lines.extend(["", "## ⚡ Utility Service Areas"])
    for util_name, areas in utilities.items():
        if areas:
            a = areas[0]
            provider = (a.get("PROVIDERNAME") or a.get("ProviderName") 
                       or a.get("PROVIDER") or a.get("NAME") or "Unknown")
            lines.append(f"- **{util_name.title()}:** {provider} ✓")
        else:
            lines.append(f"- **{util_name.title()}:** No data")
    
    # AIMS note
    lines.extend([
        "",
        "---",
        "## 🔒 AIMS-Login Required",
        "The following layers require myAIMS credentials:",
    ])
    for key, desc in SECURED_LAYERS.items():
        lines.append(f"- **{key}:** {desc}")
    
    lines.extend([
        "",
        "---",
        f"*Report generated by PlotBot v1.0 — {report['query_time_sec']}s*"
    ])
    
    return "\n".join(lines)


# ── CLI ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python plotbot_query.py '<address>'")
        print("Example: python plotbot_query.py '111 S Cherry St, Olathe, KS'")
        sys.exit(1)
    
    address = " ".join(sys.argv[1:])
    report = generate_report(address)
    print("\n" + "=" * 60)
    print(format_report_text(report))
    
    # Also dump JSON
    json_path = f"/tmp/plotbot_{address.replace(' ', '_')[:30]}.json"
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(f"\n📄 JSON saved: {json_path}")