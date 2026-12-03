#!/usr/bin/env python3
"""
Greene County PlotBot DXF Generator -- hand-drafted ink-on-vellum edition.

Port of the Johnson County hand-drafting pass to the Greene County / Springfield
engine. The sheet is laid out in PAPER INCHES and converted to world feet by
SCALE, so a scale change moves geometry and lettering together and the parcel
can be fitted to the map window instead of floating in a sea of paper.

Hand-drafted elements (all DXF entities, so they survive in CAD):
  * cream vellum ground            -- applied by greene_render.py
  * Ames lettering guides          -- AMES_GUIDE layer, non-photo blue, string-width
  * draftsman corner ticks         -- crossing overshoot at every ruled panel corner
  * technical-pen line waver       -- deterministic sub-0.5pt envelope on ink lines
  * 45-degree architectural hatch  -- subject structures; adjoiners dashed + ghosted
  * paper-halo masks               -- HALO layer cream solids behind labels
  * vector-normal course offsets   -- bearing and distance split either side of a course
  * round-number graphic scale     -- one division = one inch = SCALE feet

Title block and certification are the municipal Springfield / Greene County form
for James Gray, PLS. Seal and signature are PLACEHOLDERS. Draft, not an issued
or recordable instrument.
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment

# ---------------------------------------------------------------------------
# Style profile. A second profile is kept beside the working one so a wrong
# guess is one flag away from the known-good sheet (office-style-cloning.md).
# ---------------------------------------------------------------------------
STYLES = {
    "joco_default": {
        "paper": "#ffffff", "ink": "#000000", "guide": "#b3cfdd",
        "halo": "#ffffff", "waver_in": 0.0, "tick_in": 0.0,
        "guide_alpha": 0.0, "hatch": False,
    },
    "greene_vellum": {
        "paper": "#f4eedb", "ink": "#181512", "guide": "#b3cfdd",
        "halo": "#f7f2e4", "waver_in": 0.006, "tick_in": 0.045,
        "guide_alpha": 0.60, "hatch": True,
    },
}
ACTIVE_STYLE = "greene_vellum"
STYLE = STYLES[ACTIVE_STYLE]

# Paper geometry -- everything below is inches until configure_sheet().
PAPER_W_IN, PAPER_H_IN = 24.0, 36.0
MARGIN_IN, RECORD_TOP_IN = 1.0, 3.0
MAP_X0_IN, MAP_X1_IN = 1.0, 23.0
MAP_Y0_IN, MAP_Y1_IN = 21.0, 32.0
CERT_Y0_IN, CERT_Y1_IN = 14.5, 20.5
PANEL_Y0_IN, PANEL_Y1_IN = 8.5, 14.0
TITLE_X0_IN, TITLE_X1_IN = 1.0, 23.0
TITLE_Y0_IN, TITLE_Y1_IN = 1.0, 7.0
MAP_FILL = 0.86
SCALE_LADDER = (20.0, 30.0, 50.0)  # brief: drawn scale is only 1"=20', 30' or 50'
SCALE = 20.0
H_TITLE_IN, H_HEAD_IN = 0.28, 0.14
H_NORM_IN, H_SMALL_IN, H_TINY_IN = 0.10, 0.09, 0.08

LAYER_BOUNDARY = "BOUNDARY"
LAYER_FLOOD = "FLOOD_ZONE"
LAYER_CONTOURS = "CONTOURS"
LAYER_CONTOURS_INDEX = "CONTOURS_INDEX"
LAYER_WATER = "WATERWAYS"
LAYER_BUILDINGS = "BUILDINGS"
LAYER_HATCH = "HATCH_45"
LAYER_TITLE = "TITLE_BLOCK"
LAYER_CERT = "CERTIFICATION"
LAYER_NOTES = "NOTES"
LAYER_TEXT = "TEXT"
LAYER_LEGEND = "LEGEND"
LAYER_BORDER = "BORDER"
LAYER_VICINITY = "VICINITY"
LAYER_HALO = "HALO"
LAYER_GUIDE = "AMES_GUIDE"
LAYER_TICK = "DRAFT_TICK"
RENDER_SKIP_LAYERS = (LAYER_HALO, LAYER_GUIDE)
WKID = 102698

SHEET_W = SHEET_H = 0.0
MARGIN = RECORD_TOP = 0.0
MAP_X0 = MAP_X1 = MAP_Y0 = MAP_Y1 = MAP_W = MAP_H = 0.0
MAP_CX = MAP_CY = 0.0
CERT_Y0 = CERT_Y1 = PANEL_Y0 = PANEL_Y1 = 0.0
TITLE_X0 = TITLE_X1 = TITLE_Y0 = TITLE_Y1 = 0.0
H_TITLE = H_HEAD = H_NORM = H_SMALL = H_TINY = 0.0
LAST_SHEET: dict = {}


def inch(v: float) -> float:
    return float(v) * SCALE


def configure_sheet(scale: float) -> None:
    global SCALE, SHEET_W, SHEET_H, MARGIN, RECORD_TOP
    global MAP_X0, MAP_X1, MAP_Y0, MAP_Y1, MAP_W, MAP_H, MAP_CX, MAP_CY
    global PANEL_Y0, PANEL_Y1, CERT_Y0, CERT_Y1
    global TITLE_X0, TITLE_X1, TITLE_Y0, TITLE_Y1
    global H_TITLE, H_HEAD, H_NORM, H_SMALL, H_TINY
    SCALE = float(scale)
    SHEET_W, SHEET_H = inch(PAPER_W_IN), inch(PAPER_H_IN)
    MARGIN, RECORD_TOP = inch(MARGIN_IN), inch(RECORD_TOP_IN)
    MAP_X0, MAP_X1 = inch(MAP_X0_IN), inch(MAP_X1_IN)
    MAP_Y0, MAP_Y1 = inch(MAP_Y0_IN), inch(MAP_Y1_IN)
    MAP_W, MAP_H = MAP_X1 - MAP_X0, MAP_Y1 - MAP_Y0
    MAP_CX, MAP_CY = (MAP_X0 + MAP_X1) / 2, (MAP_Y0 + MAP_Y1) / 2
    CERT_Y0, CERT_Y1 = inch(CERT_Y0_IN), inch(CERT_Y1_IN)
    PANEL_Y0, PANEL_Y1 = inch(PANEL_Y0_IN), inch(PANEL_Y1_IN)
    TITLE_X0, TITLE_X1 = inch(TITLE_X0_IN), inch(TITLE_X1_IN)
    TITLE_Y0, TITLE_Y1 = inch(TITLE_Y0_IN), inch(TITLE_Y1_IN)
    H_TITLE, H_HEAD = inch(H_TITLE_IN), inch(H_HEAD_IN)
    H_NORM, H_SMALL, H_TINY = inch(H_NORM_IN), inch(H_SMALL_IN), inch(H_TINY_IN)


def choose_scale(w_ft: float, h_ft: float,
                 win_w_in: float = MAP_X1_IN - MAP_X0_IN,
                 win_h_in: float = MAP_Y1_IN - MAP_Y0_IN) -> float:
    """Smallest feet/inch ladder step that fits the parcel at MAP_FILL."""
    need = max(w_ft / (win_w_in * MAP_FILL), h_ft / (win_h_in * MAP_FILL))
    for s in SCALE_LADDER:
        if s >= need:
            return s
    return SCALE_LADDER[-1]


configure_sheet(SCALE)

# ---------------------------------------------------------------------------
# Math and geometry
# ---------------------------------------------------------------------------

def dms(deg: float) -> str:
    d = int(abs(deg))
    m = int((abs(deg) - d) * 60)
    s = int((abs(deg) - d - m / 60) * 3600)
    return f"{d}\u00b0{m:02d}'{s:02d}\""


def bearing_distance_from_coords(x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 0.001:
        return "N 0\u00b000'00\" E", 0.0
    az = math.degrees(math.atan2(dx, dy)) % 360.0
    if az <= 90:
        quad = f"N {dms(az)} E"
    elif az <= 180:
        quad = f"S {dms(180 - az)} E"
    elif az <= 270:
        quad = f"S {dms(az - 180)} W"
    else:
        quad = f"N {dms(360 - az)} W"
    return quad, dist


def stateplane_to_dxf(x, y, center_x, center_y):
    return (x - center_x + MAP_CX, y - center_y + MAP_CY)


def clip_path_to_window(points, cx, cy, radius):
    segments, current = [], []
    for pt in points:
        dx, dy = pt[0] - cx, pt[1] - cy
        if dx * dx + dy * dy <= radius * radius:
            current.append(pt)
        else:
            if len(current) >= 2:
                segments.append(current)
            current = []
    if len(current) >= 2:
        segments.append(current)
    return segments


def clip_path_to_draw_window(path, cx, cy):
    pad = inch(0.5)
    xmin, xmax = MAP_X0 - pad, MAP_X1 + pad
    ymin, ymax = MAP_Y0 - pad, MAP_Y1 + pad
    segments, current = [], []
    for pt in path:
        if xmin <= pt[0] <= xmax and ymin <= pt[1] <= ymax:
            current.append(pt)
        else:
            if len(current) >= 2:
                segments.append(current)
            current = []
    if len(current) >= 2:
        segments.append(current)
    return segments


def get_parcel_bounds(parcel_geom):
    if not parcel_geom or not parcel_geom.get("rings"):
        return None
    coords = [c for ring in parcel_geom["rings"] for c in ring]
    if not coords:
        return None
    xs, ys = [c[0] for c in coords], [c[1] for c in coords]
    return {"xmin": min(xs), "ymin": min(ys), "xmax": max(xs), "ymax": max(ys)}


def polygon_area_sqft(ring):
    if len(ring) < 3:
        return 0.0
    return abs(sum(ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
                   for i in range(len(ring) - 1))) / 2.0


def centroid(poly):
    if not poly:
        return (0.0, 0.0)
    return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))


def point_in_poly(px, py, poly):
    inside, j = False, len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and \
           (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside


# ---------------------------------------------------------------------------
# Hand-drafted primitives
# ---------------------------------------------------------------------------

def _waver(pts, amplitude=None):
    amp = inch(STYLE["waver_in"]) if amplitude is None else amplitude
    if amp <= 0 or len(pts) < 2:
        return list(pts)
    out = [tuple(pts[0])]
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy)
        if ln < 1e-9:
            out.append((x2, y2))
            continue
        nx, ny = -dy / ln, dx / ln
        steps = max(2, min(36, int(ln / max(inch(0.25), 1e-6)) + 2))
        for k in range(1, steps + 1):
            t = k / steps
            px, py = x1 + t * dx, y1 + t * dy
            env = math.sin(math.pi * t)
            seed = px * 11.3 + py * 17.7 + i * 7.1
            wob = amp * env * (0.65 * math.sin(seed) + 0.35 * math.cos(seed * 2.3))
            out.append((px + nx * wob, py + ny * wob))
    return out


def _ink_polyline(msp, pts, layer, closed=False, lineweight=25, waver=True):
    p = _waver(pts) if waver else list(pts)
    if closed and p and p[0] != p[-1]:
        p = p + [p[0]]
    return msp.add_lwpolyline(p, close=closed,
                              dxfattribs={"layer": layer, "lineweight": lineweight})


def _corner_ticks(msp, x0, y0, x1, y1, layer=LAYER_TICK, length=None):
    L = inch(STYLE["tick_in"]) / 2 if length is None else length / 2
    if L <= 0:
        return
    for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        msp.add_line((cx - L, cy), (cx + L, cy), dxfattribs={"layer": layer, "lineweight": 13})
        msp.add_line((cx, cy - L), (cx, cy + L), dxfattribs={"layer": layer, "lineweight": 13})


def _mask_rect(msp, cx, cy, w, h, rotation=0.0):
    """Paper-coloured halo: SOLID on HALO layer, painted by the renderer.

    SOLID corner order is bottom-left, bottom-right, top-left, top-right.
    """
    hw, hh = w / 2, h / 2
    cx = min(max(cx, MARGIN + hw), SHEET_W - MARGIN - hw)
    cy = min(max(cy, MARGIN + hh), SHEET_H - MARGIN - hh)
    corners = [(-hw, -hh), (hw, -hh), (-hw, hh), (hw, hh)]
    if rotation:
        rad = math.radians(rotation)
        c, s = math.cos(rad), math.sin(rad)
        corners = [(vx * c - vy * s, vx * s + vy * c) for vx, vy in corners]
    msp.add_solid([(cx + vx, cy + vy) for vx, vy in corners],
                  dxfattribs={"layer": LAYER_HALO})


def _ames_guide(msp, x, y, text, height):
    """Ames lettering guide, width fitted to the string, not a fixed form."""
    guide_h = height * 0.72
    w = max(inch(0.30), len(text) * height * 0.56)
    msp.add_line((x - inch(0.02), y - guide_h * 0.48),
                 (x + w, y - guide_h * 0.48),
                 dxfattribs={"layer": LAYER_GUIDE, "lineweight": 22})


def _add_text(msp, text, x, y, height, layer=LAYER_TEXT, rotation=0.0,
              align=TextEntityAlignment.MIDDLE_CENTER, mask=False, guide=False,
              bold=False):
    if guide:
        _ames_guide(msp, x, y, text, height)
    if mask:
        w = len(text) * 0.60 * height + inch(0.20)
        h = height * 1.6
        if align == TextEntityAlignment.LEFT:
            _mask_rect(msp, x + w / 2, y, w, h, rotation)
        elif align == TextEntityAlignment.RIGHT:
            _mask_rect(msp, x - w / 2, y, w, h, rotation)
        else:
            _mask_rect(msp, x, y, w, h, rotation)
    return msp.add_text(text, dxfattribs={
        "layer": layer, "height": height, "rotation": rotation,
    }).set_placement((x, y), align=align)


def _hatch_45(poly, spacing):
    """45-degree architectural hatch segments clipped inside a polygon."""
    if len(poly) < 3:
        return []
    cs = [p[0] + p[1] for p in poly]
    out = []
    for k in range(int(math.floor(min(cs) / spacing)), int(math.ceil(max(cs) / spacing)) + 1):
        c = k * spacing
        hits = []
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            va, vb = a[0] + a[1] - c, b[0] + b[1] - c
            if (va <= 0 <= vb) or (vb <= 0 <= va):
                if abs(vb - va) < 1e-12:
                    continue
                t = -va / (vb - va)
                if 0.0 <= t <= 1.0:
                    hits.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        hits.sort(key=lambda p: p[0])
        dedup = []
        for p in hits:
            if not dedup or math.dist(p, dedup[-1]) > 1e-7:
                dedup.append(p)
        for i in range(0, len(dedup) - 1, 2):
            if math.dist(dedup[i], dedup[i + 1]) > spacing * 0.35:
                out.append((dedup[i], dedup[i + 1]))
    return out


# ---------------------------------------------------------------------------
# Sheet furniture
# ---------------------------------------------------------------------------

def _setup_layers(doc):
    defs = [
        (LAYER_BOUNDARY, 50), (LAYER_FLOOD, 25), (LAYER_CONTOURS, 9),
        (LAYER_CONTOURS_INDEX, 13), (LAYER_WATER, 25), (LAYER_BUILDINGS, 20),
        (LAYER_HATCH, 9), (LAYER_TITLE, 35), (LAYER_CERT, 13), (LAYER_NOTES, 9),
        (LAYER_TEXT, 13), (LAYER_LEGEND, 9), (LAYER_BORDER, 40),
        (LAYER_VICINITY, 13), (LAYER_TICK, 13),
    ]
    for name, lw in defs:
        layer = doc.layers.add(name)
        layer.color = 7
        layer.lineweight = lw
        layer.linetype = "Continuous"
    doc.layers.add(LAYER_HALO).color = 7
    guide = doc.layers.add(LAYER_GUIDE)
    guide.color = 4
    guide.lineweight = 22


def _draw_sheet_border(msp):
    _ink_polyline(msp, [(MARGIN, MARGIN), (SHEET_W - MARGIN, MARGIN),
                        (SHEET_W - MARGIN, SHEET_H - MARGIN),
                        (MARGIN, SHEET_H - MARGIN), (MARGIN, MARGIN)],
                  LAYER_BORDER, lineweight=50)
    _corner_ticks(msp, MARGIN, MARGIN, SHEET_W - MARGIN, SHEET_H - MARGIN)
    inset = inch(0.25)
    _ink_polyline(msp, [(MARGIN + inset, MARGIN + inset),
                        (SHEET_W - MARGIN - inset, MARGIN + inset),
                        (SHEET_W - MARGIN - inset, SHEET_H - MARGIN - inset),
                        (MARGIN + inset, SHEET_H - MARGIN - inset),
                        (MARGIN + inset, MARGIN + inset)],
                  LAYER_BORDER, lineweight=13)


def _draw_map_neatline(msp):
    _ink_polyline(msp, [(MAP_X0, MAP_Y0), (MAP_X1, MAP_Y0),
                        (MAP_X1, MAP_Y1), (MAP_X0, MAP_Y1), (MAP_X0, MAP_Y0)],
                  LAYER_BORDER, lineweight=20)
    _corner_ticks(msp, MAP_X0, MAP_Y0, MAP_X1, MAP_Y1)


def _draw_north_arrow(msp):
    x, y = MAP_X1 - inch(1.0), MAP_Y1 - inch(1.1)
    s = inch(0.45)
    _ink_polyline(msp, [(x, y + s), (x - s * 0.35, y - s * 0.4),
                        (x + s * 0.35, y - s * 0.4), (x, y + s)],
                  LAYER_TITLE, lineweight=30)
    _add_text(msp, "N", x, y + s + inch(0.22), H_HEAD, layer=LAYER_TITLE, bold=True)


def _draw_scale_bar(msp):
    """One division = exactly one inch = SCALE feet: round tick labels only."""
    x = MAP_X0 + inch(0.45)
    y = MAP_Y0 + inch(0.55)
    div = SCALE
    count = 4
    w = inch(0.18)
    _mask_rect(msp, x + count * div / 2, y - inch(0.30),
               count * div + inch(0.7), inch(0.9))
    for i in range(count):
        sx = x + i * div
        if i % 2 == 0:
            msp.add_solid([(sx, y), (sx + div, y), (sx, y + w), (sx + div, y + w)],
                          dxfattribs={"layer": LAYER_TITLE})
        msp.add_line((sx, y), (sx, y - w * 0.6),
                     dxfattribs={"layer": LAYER_TITLE, "lineweight": 20})
        _add_text(msp, "0" if i == 0 else f"{int(i * div)}", sx, y - inch(0.28),
                  H_TINY, layer=LAYER_TITLE)
    sx = x + count * div
    msp.add_line((sx, y), (sx, y - w * 0.6),
                 dxfattribs={"layer": LAYER_TITLE, "lineweight": 20})
    _add_text(msp, f"{int(count * div)}", sx, y - inch(0.28), H_TINY, layer=LAYER_TITLE)
    _add_text(msp, f"SCALE: 1 INCH = {int(SCALE)} FEET", x + count * div / 2,
              y + inch(0.34), H_SMALL, layer=LAYER_TITLE)


def _panel(msp, x0, y0, x1, y1, layer, title, title_h=None):
    _ink_polyline(msp, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)],
                  layer, lineweight=13)
    _corner_ticks(msp, x0, y0, x1, y1)
    _add_text(msp, title, x0 + inch(0.25), y1 - inch(0.45), title_h or H_HEAD,
              layer=layer, align=TextEntityAlignment.LEFT, bold=True)


def _draw_legend(msp):
    x0, y0 = inch(1.4), PANEL_Y1 - inch(0.8)
    x1, y1 = inch(8.2), PANEL_Y0 + inch(0.8)
    _panel(msp, x0, y0, x1, y1, LAYER_LEGEND, "LEGEND")
    items = [("PROPERTY BOUNDARY", LAYER_BOUNDARY),
             ("SUBJECT STRUCTURE (HATCHED)", LAYER_HATCH),
             ("ADJOINER STRUCTURE (DASHED)", LAYER_BUILDINGS),
             ("INDEX CONTOUR", LAYER_CONTOURS_INDEX),
             ("5-FT CONTOUR", LAYER_CONTOURS),
             ("FEMA FLOOD ZONE", LAYER_FLOOD),
             ("WATERWAY", LAYER_WATER),
             ("AMES LETTERING GUIDE", LAYER_GUIDE)]
    row = inch(0.44)
    for i, (label, layer) in enumerate(items):
        ly = y1 - inch(0.90) - i * row
        msp.add_line((x0 + inch(0.3), ly), (x0 + inch(1.3), ly),
                     dxfattribs={"layer": layer, "lineweight": 25})
        _add_text(msp, label, x0 + inch(1.55), ly, H_TINY,
                  layer=LAYER_LEGEND, align=TextEntityAlignment.LEFT)


def _draw_vicinity(msp, address):
    x0, y0 = inch(9.0), PANEL_Y1 - inch(0.8)
    x1, y1 = inch(14.6), PANEL_Y0 + inch(0.8)
    _panel(msp, x0, y0, x1, y1, LAYER_VICINITY,
           "VICINITY MAP (SCHEMATIC)", title_h=H_TINY)
    parts = address.split(" ", 1)
    street = parts[1].upper() if len(parts) > 1 else "SITE"
    sy = (y0 + y1) / 2 - inch(0.4)
    msp.add_line((x0 + inch(0.3), sy), (x1 - inch(0.3), sy),
                 dxfattribs={"layer": LAYER_VICINITY, "lineweight": 20})
    _add_text(msp, street[:22], (x0 + x1) / 2, sy - inch(0.3), H_TINY,
              layer=LAYER_VICINITY, mask=True)
    sx, scy = (x0 + x1) / 2, sy + inch(0.65)
    msp.add_circle((sx, scy), inch(0.09),
                   dxfattribs={"layer": LAYER_BOUNDARY, "lineweight": 25})
    _add_text(msp, "SITE", sx, scy + inch(0.28), H_TINY,
              layer=LAYER_VICINITY, mask=True)


def _wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


def _draw_notes(msp, report, address, city):
    x0, y0 = inch(15.3), PANEL_Y1 - inch(0.8)
    x1, y1 = inch(22.6), PANEL_Y0 + inch(0.8)
    _panel(msp, x0, y0, x1, y1, LAYER_NOTES, "GENERAL NOTES")
    flood = report.get("flood", {})
    zone = ", ".join(f"Zone {z.get('zone', '?')}"
                     for z in flood.get("flood_zones", [])[:2]) or "Zone X"
    zon = report.get("zoning", {}).get("zoning", [])
    zname = zon[0].get("PLANZONE", "N/A") if zon else "N/A"
    notes = [
        f"1. SITE: {address}, {city}, MO 65807.",
        f"2. FEMA: {zone}{' (SFHA)' if flood.get('sfha') else ' (outside SFHA)'}.",
        f"3. ZONING: {zname} (City of Springfield).",
        "4. BEARINGS ARE GRID; GROUND FACTORS NOT APPLIED.",
        "5. NO MONUMENTS OR USPLSS TIES OBSERVED IN PUBLIC DATA.",
        "6. FIELD VERIFICATION AND RECORD RESEARCH REQUIRED.",
    ]
    row = inch(0.52)
    for i, note in enumerate(notes):
        for j, line in enumerate(_wrap(note, 62)):
            _add_text(msp, line, x0 + inch(0.28),
                      y1 - inch(0.90) - (i * row + j * inch(0.30)), H_TINY,
                      layer=LAYER_NOTES, align=TextEntityAlignment.LEFT, guide=True)
    _add_text(msp, "DRAFT - NOT ISSUED - NOT FOR RECORDATION",
              (x0 + x1) / 2, y0 + inch(0.35), H_TINY, layer=LAYER_NOTES)


# ---------------------------------------------------------------------------
# Parcel boundary and overlays
# ---------------------------------------------------------------------------

def _draw_parcel_boundary(msp, parcel_geom, cx, cy):
    exterior = parcel_geom["rings"][0]
    if len(exterior) < 4:
        return []
    dxf_points = [stateplane_to_dxf(c[0], c[1], cx, cy) for c in exterior[:-1]]
    _ink_polyline(msp, dxf_points, LAYER_BOUNDARY, closed=True, lineweight=50)
    pob = dxf_points[0]
    msp.add_circle(pob, inch(0.09),
                   dxfattribs={"layer": LAYER_BOUNDARY, "lineweight": 25})
    _add_text(msp, "POB", pob[0], pob[1] - inch(0.42), H_TINY,
              layer=LAYER_BOUNDARY, mask=True)

    ctr = centroid(dxf_points)
    placed = []

    def bbox(x, y, text, h, rot):
        rad = math.radians(rot)
        w, hh = len(text) * 0.60 * h, h * 1.2
        cs = [(-w / 2, -hh / 2), (w / 2, -hh / 2), (w / 2, hh / 2), (-w / 2, hh / 2)]
        pts = [(x + vx * math.cos(rad) - vy * math.sin(rad),
                y + vx * math.sin(rad) + vy * math.cos(rad)) for vx, vy in cs]
        return (min(p[0] for p in pts), min(p[1] for p in pts),
                max(p[0] for p in pts), max(p[1] for p in pts))

    def overlaps(a, b, pad):
        return not (a[2] < b[0] - pad or b[2] < a[0] - pad or
                    a[3] < b[1] - pad or b[3] < a[1] - pad)

    for i in range(len(dxf_points)):
        p1, p2 = dxf_points[i], dxf_points[(i + 1) % len(dxf_points)]
        o1, o2 = exterior[i], exterior[(i + 1) % len(exterior[:-1])]
        bearing, dist = bearing_distance_from_coords(o1[0], o1[1], o2[0], o2[1])
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        vx, vy = p2[0] - p1[0], p2[1] - p1[1]
        ln = math.hypot(vx, vy) or 1.0
        nx, ny = -vy / ln, vx / ln
        rot = math.degrees(math.atan2(vy, vx))
        if rot > 90:
            rot -= 180
        elif rot < -90:
            rot += 180
        if (mx - ctr[0]) * nx + (my - ctr[1]) * ny < 0:
            nx, ny = -nx, -ny
        off = inch(0.22)
        labels = [(bearing, mx + nx * off, my + ny * off),
                  (f"{dist:.2f} ft", mx - nx * off, my - ny * off)]
        for text, lx, ly in labels:
            box = bbox(lx, ly, text, H_TINY, rot)
            push = 0
            while box[0] < MAP_X0 or box[2] > MAP_X1 or box[1] < MAP_Y0 or box[3] > MAP_Y1:
                lx -= nx * inch(0.10)
                ly -= ny * inch(0.10)
                push += 1
                box = bbox(lx, ly, text, H_TINY, rot)
                if push > 14:
                    break
            _add_text(msp, text, lx, ly, H_TINY, layer=LAYER_TEXT,
                      rotation=rot, mask=True)
            placed.append(box)
    return dxf_points


def _draw_flood_zones(msp, flood, cx, cy):
    zones = flood.get("flood_zones", [])
    if not zones:
        return
    label = ", ".join(f"Zone {z.get('zone', '?')}" for z in zones[:2])
    _add_text(msp, f"FEMA {label}{' SFHA' if flood.get('sfha') else ' OUTSIDE SFHA'}",
              MAP_X0 + inch(0.4), MAP_Y1 - inch(0.5), H_SMALL,
              layer=LAYER_FLOOD, align=TextEntityAlignment.LEFT, mask=True)
    if not flood.get("sfha"):
        return
    for zone in zones:
        for ring in (zone.get("geometry") or {}).get("rings", []):
            for seg in clip_path_to_draw_window(ring, cx, cy):
                pts = [stateplane_to_dxf(c[0], c[1], cx, cy)
                       for c in seg[::max(1, len(seg) // 400)]]
                if len(pts) >= 3:
                    msp.add_lwpolyline(pts, close=True,
                                       dxfattribs={"layer": LAYER_FLOOD, "lineweight": 20})


def _draw_zoning(msp, zoning, cx, cy):
    zones = zoning.get("zoning", [])
    if not zones:
        return
    name = zones[0].get("PLANZONE", "N/A")
    pd = zones[0].get("PDNUM", "")
    txt = f"ZONING: {name}" + (f" (PD {pd})" if pd and str(pd).strip() else "")
    _add_text(msp, txt, MAP_X0 + inch(0.4), MAP_Y1 - inch(0.95), H_SMALL,
              layer=LAYER_FLOOD, align=TextEntityAlignment.LEFT, mask=True)


def _draw_contours(msp, contours, cx, cy):
    if "error" in contours:
        return
    for key, layer, lw in (("contours_5ft", LAYER_CONTOURS, 9),
                           ("contours_10ft_index", LAYER_CONTOURS_INDEX, 13)):
        for con in contours.get(key, []):
            geom = con.get("_geometry") or {}
            elev = con.get("Contour")
            for path in geom.get("paths", []):
                for seg in clip_path_to_window(path, cx, cy, inch(30)):
                    for part in clip_path_to_draw_window(seg, cx, cy):
                        pts = [stateplane_to_dxf(c[0], c[1], cx, cy) for c in part]
                        if len(pts) < 2:
                            continue
                        msp.add_lwpolyline(pts, dxfattribs={"layer": layer, "lineweight": lw})
                        if elev is not None and key == "contours_10ft_index" and len(pts) > 4:
                            mid = pts[len(pts) // 2]
                            if MAP_X0 < mid[0] < MAP_X1 and MAP_Y0 < mid[1] < MAP_Y1:
                                _add_text(msp, str(int(elev)), mid[0], mid[1], H_TINY,
                                          layer=layer, mask=True)


def _draw_waterways(msp, waterways, cx, cy):
    for w in waterways.get("waterways", [])[:5]:
        geom = w.get("_geometry") or {}
        for key in ("rings", "paths"):
            for ring in geom.get(key, []):
                for seg in clip_path_to_draw_window(ring, cx, cy):
                    pts = [stateplane_to_dxf(c[0], c[1], cx, cy) for c in seg]
                    if len(pts) >= 3:
                        msp.add_lwpolyline(pts, close=(key == "rings"),
                                           dxfattribs={"layer": LAYER_WATER, "lineweight": 20})


def _building_polys(buildings, cx, cy):
    polys = []
    for b in buildings.get("buildings", [])[:40]:
        for ring in (b.get("_geometry") or {}).get("rings", []):
            pts = [stateplane_to_dxf(c[0], c[1], cx, cy) for c in ring]
            if len(pts) >= 3:
                polys.append((b, pts))
    return polys


def _draw_buildings(msp, buildings, cx, cy, subject_ring):
    for b, pts in _building_polys(buildings, cx, cy):
        c = centroid(pts)
        if not (MAP_X0 - inch(1) < c[0] < MAP_X1 + inch(1) and
                MAP_Y0 - inch(1) < c[1] < MAP_Y1 + inch(1)):
            continue
        if point_in_poly(c[0], c[1], subject_ring):
            _ink_polyline(msp, pts, LAYER_BUILDINGS, closed=True, lineweight=20)
            if STYLE["hatch"]:
                for a, z in _hatch_45(pts, inch(0.10)):
                    msp.add_line(a, z, dxfattribs={"layer": LAYER_HATCH, "lineweight": 18})
            use = str(b.get("Use", "")).strip()
            _add_text(msp, (use.upper()[:20] if use else "STRUCTURE"),
                      c[0], c[1] + inch(0.22), H_TINY,
                      layer=LAYER_BUILDINGS, mask=True)
        else:
            msp.add_lwpolyline(pts + [pts[0]], close=True,
                               dxfattribs={"layer": LAYER_BUILDINGS,
                                           "linetype": "DASHED", "lineweight": 9})
            _add_text(msp, "(ADJ.)", c[0], c[1], H_TINY,
                      layer=LAYER_BUILDINGS, mask=True)


# ---------------------------------------------------------------------------
# Municipal Springfield / James Gray PLS title block + 20 CSR certification
# ---------------------------------------------------------------------------

def _draw_title_block(msp, address, city, parcel, report, parcel_geom):
    x0, y0, x1, y1 = TITLE_X0, TITLE_Y0, TITLE_X1, TITLE_Y1
    _ink_polyline(msp, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)],
                  LAYER_TITLE, lineweight=40)
    _corner_ticks(msp, x0, y0, x1, y1)
    inset = inch(0.16)
    msp.add_lwpolyline([(x0 + inset, y0 + inset), (x1 - inset, y0 + inset),
                        (x1 - inset, y1 - inset), (x0 + inset, y1 - inset),
                        (x0 + inset, y0 + inset)],
                       dxfattribs={"layer": LAYER_TITLE, "lineweight": 13})
    left = x0 + inch(0.35)
    right = x1 - inch(0.35)
    pin = parcel.get("PIN", "N/A")
    area = polygon_area_sqft(parcel_geom["rings"][0])
    geo = report.get("geocode", {})
    gx, gy = geo.get("x", 0) or 0, geo.get("y", 0) or 0
    cx1 = x0 + inch(7.6)
    msp.add_line((cx1, y0 + inset), (cx1, y1 - inset),
                 dxfattribs={"layer": LAYER_TITLE, "lineweight": 13})
    rows1 = [
        ("CITY OF SPRINGFIELD / GREENE COUNTY, MISSOURI", H_HEAD, True),
        ("BOUNDARY SURVEY PLAT", H_TITLE, True),
        (f"SITUATED: {address}, {city}, MO", H_SMALL, False),
        (f"PARCEL ID (PIN): {pin}", H_SMALL, False),
        (f"AREA: {area:,.0f} SQ FT ({area / 43560:.3f} AC)", H_SMALL, False),
        (f"SURVEY FOR: {parcel.get('OWN1', 'RECORD OWNER')}", H_SMALL, False),
        (f"DATE: {datetime.now().strftime('%m/%d/%Y')}    SCALE: 1 IN = {int(SCALE)} FT", H_TINY, False),
        (f"COORDINATES: {gx:,.2f} E, {gy:,.2f} N (NAD83, MO SP WEST, WKID {WKID})", H_TINY, False),
    ]
    for i, (txt, h, bold) in enumerate(rows1):
        _add_text(msp, txt, left, y1 - inch(0.55) - i * inch(0.62), h,
                  layer=LAYER_TITLE, align=TextEntityAlignment.LEFT,
                  guide=not bold, bold=bold)
    rows2 = [
        ("REGISTERED LAND SURVEYOR", H_HEAD, True),
        ("JAMES GRAY, PLS -- PLACEHOLDER", H_SMALL, False),
        ("MISSOURI PLS NO. __________", H_SMALL, False),
        ("SEAL / SIGNATURE / DATE", H_SMALL, False),
        ("(REQUIRED BEFORE ISSUANCE)", H_TINY, False),
        ("DRAWN BY: PLOTBOT GREENE  CHECKED BY: __________", H_TINY, False),
        ("STATUS: DRAFT -- NOT RECORDED", H_TINY, True),
    ]
    for i, (txt, h, bold) in enumerate(rows2):
        _add_text(msp, txt, cx1 + inch(0.35), y1 - inch(0.55) - i * inch(0.62), h,
                  layer=LAYER_TITLE, align=TextEntityAlignment.LEFT,
                  guide=not bold, bold=bold)
    scx, scy = right - inch(1.0), y0 + inch(0.95)
    msp.add_circle((scx, scy), inch(0.72),
                   dxfattribs={"layer": LAYER_TITLE, "lineweight": 20})
    msp.add_circle((scx, scy), inch(0.60),
                   dxfattribs={"layer": LAYER_TITLE, "lineweight": 9})
    _add_text(msp, "SEAL", scx, scy + inch(0.28), H_TINY, layer=LAYER_TITLE)
    _add_text(msp, "PLACEHOLDER", scx, scy - inch(0.28), H_TINY, layer=LAYER_TITLE)
    msp.add_line((cx1 + inch(0.35), y0 + inch(0.42)), (scx - inch(1.0), y0 + inch(0.42)),
                 dxfattribs={"layer": LAYER_TITLE, "lineweight": 13})
    _add_text(msp, "SIGNATURE (PLACEHOLDER)",
              (cx1 + inch(0.35) + scx - inch(1.0)) / 2, y0 + inch(0.58),
              H_TINY, layer=LAYER_TITLE)


def _draw_certification(msp):
    """20 CSR 2030-16 template. The compliance sentence is verbatim.

    Two columns in a 6-inch band: the certification reads as one block and the
    three supporting panels no longer sit inside an empty 12-inch rectangle.
    """
    y0, y1 = CERT_Y0, CERT_Y1
    x0, x1 = inch(1.0), inch(23.0)
    xmid = (x0 + x1) / 2
    _ink_polyline(msp, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)],
                  LAYER_CERT, lineweight=13)
    _corner_ticks(msp, x0, y0, x1, y1)
    msp.add_line((xmid, y0 + inch(0.1)), (xmid, y1 - inch(0.1)),
                 dxfattribs={"layer": LAYER_CERT, "lineweight": 13})
    _add_text(msp,
              "CERTIFICATION -- 20 CSR 2030-16 (MISSOURI STANDARDS FOR PROPERTY BOUNDARY SURVEYS)",
              (x0 + x1) / 2, y1 - inch(0.45), H_HEAD, layer=LAYER_CERT, bold=True)
    statements = [
        "This survey was executed in accordance with the Missouri Standards for Property Boundary Surveys (20 CSR 2030-16).",
        "PROPERTY TYPE: URBAN (CITY OF SPRINGFIELD). DIRECTIONAL REFERENCE: GRID NORTH, NAD83 MISSOURI STATE PLANE, WEST ZONE.",
        "BASIS OF BEARINGS: COORDINATE GRID, WKID 102698. UNITS: US SURVEY FEET, HORIZONTAL AT GROUND SURFACE.",
        "URBAN RELATIVE POSITIONAL PRECISION LIMIT: 0.07 FT + 50 PPM (1:10,000). MEASURED CLOSURE: NOT VERIFIED.",
        "MONUMENTS: NO FOUND/SET DESCRIPTION IS AVAILABLE IN PUBLIC DATA. FIELD VERIFICATION REQUIRED.",
        "SOURCE: GREENE COUNTY ASSESSOR PARCEL FABRIC. RECORD DOCUMENT AND USPLSS TIE: TO BE CONFIRMED.",
        "ADJOINERS: IDENTITIES AND DEED REFERENCES NOT IN PUBLIC DATA; TO BE ADDED FROM RECORD RESEARCH.",
    ]
    cols = ((x0 + inch(0.35), xmid - inch(0.35), statements[:4]),
            (xmid + inch(0.35), x1 - inch(0.35), statements[4:]))
    for xa, xb, group in cols:
        cy = y1 - inch(1.05)
        for s in group:
            lines = _wrap(s, 78)
            for j, line in enumerate(lines):
                _add_text(msp, line, xa, cy - j * inch(0.28), H_TINY,
                          layer=LAYER_CERT, align=TextEntityAlignment.LEFT,
                          guide=True)
            cy -= inch(0.28) * len(lines) + inch(0.18)
    sy = y0 + inch(0.50)
    msp.add_line((x0 + inch(0.5), sy + inch(0.48)), (xmid - inch(1.0), sy + inch(0.48)),
                 dxfattribs={"layer": LAYER_CERT, "lineweight": 13})
    _add_text(msp, "PLS SIGNATURE / DATE (PLACEHOLDER)", xmid / 2, sy + inch(0.62),
              H_TINY, layer=LAYER_CERT)
    _add_text(msp, "NOT VALID UNTIL SIGNED AND SEALED. DRAFT -- NOT FOR RECORDATION.",
              xmid + (x1 - xmid) / 2, sy + inch(0.62), H_TINY, layer=LAYER_CERT)


def _draw_informational_note(msp):
    _add_text(msp,
              "INFORMATIONAL DRAFT PREPARED BY PLOTBOT GREENE FROM PUBLIC GIS. NOT A LEGAL SURVEY. NOT FOR RECORDATION.",
              (MAP_X0 + MAP_X1) / 2, SHEET_H - RECORD_TOP - inch(0.45), H_TINY,
              layer=LAYER_NOTES, mask=True)
    _add_text(msp, "3-INCH RECORDING MARGIN RESERVED", (MAP_X0 + MAP_X1) / 2,
              SHEET_H - inch(0.45), H_TINY, layer=LAYER_NOTES)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def create_plat(report: dict, output_path: str = None) -> str:
    geo = report.get("geocode", {})
    if "error" in report or geo.get("error"):
        return "ERROR: " + str(report.get("error") or geo.get("error"))
    parcels = report.get("parcel", {}).get("parcels", [])
    if not parcels:
        return "ERROR: No parcel found - cannot generate plat without property boundary"
    parcel = parcels[0]
    parcel_geom = parcel.get("_geometry")
    if not parcel_geom or not parcel_geom.get("rings"):
        return "ERROR: No parcel geometry found - cannot generate boundary"

    address = geo.get("address", "Unknown")
    city = report.get("city", "Springfield")
    bounds = get_parcel_bounds(parcel_geom)
    scale = choose_scale(bounds["xmax"] - bounds["xmin"], bounds["ymax"] - bounds["ymin"])
    configure_sheet(scale)
    cx = (bounds["xmin"] + bounds["xmax"]) / 2
    cy = (bounds["ymin"] + bounds["ymax"]) / 2
    if output_path is None:
        slug = address.lower().replace(" ", "_").replace(",", "").replace(".", "")[:50]
        output_path = f"greene_plat_{slug}.dxf"

    doc = ezdxf.new("R2013", setup=True)
    doc.units = units.FT
    msp = doc.modelspace()
    _setup_layers(doc)
    _draw_sheet_border(msp)
    _draw_map_neatline(msp)
    subject = _draw_parcel_boundary(msp, parcel_geom, cx, cy)

    flood = report.get("flood", {})
    zoning = report.get("zoning", {})
    contours = report.get("contours", {})
    waterways = report.get("waterways", {})
    buildings = report.get("buildings", {})
    if flood.get("in_flood_zone"):
        _draw_flood_zones(msp, flood, cx, cy)
    _draw_zoning(msp, zoning, cx, cy)
    _draw_contours(msp, contours, cx, cy)
    _draw_waterways(msp, waterways, cx, cy)
    _draw_buildings(msp, buildings, cx, cy, subject)

    _draw_certification(msp)
    _draw_legend(msp)
    _draw_vicinity(msp, address)
    _draw_notes(msp, report, address, city)
    _draw_north_arrow(msp)
    _draw_scale_bar(msp)
    _draw_title_block(msp, address, city, parcel, report, parcel_geom)
    _draw_informational_note(msp)

    doc.saveas(output_path)
    LAST_SHEET.clear()
    LAST_SHEET.update({
        "scale": SCALE, "sheet_in": (PAPER_W_IN, PAPER_H_IN),
        "map_in": (MAP_X0_IN, MAP_Y0_IN, MAP_X1_IN, MAP_Y1_IN),
        "parcel_ft": (bounds["xmin"], bounds["ymin"], bounds["xmax"], bounds["ymax"]),
        "style": ACTIVE_STYLE,
    })
    with open(os.path.splitext(output_path)[0] + ".meta.json", "w") as fh:
        json.dump(LAST_SHEET, fh, indent=1)
    return output_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python greene_dxf.py '<address>' [city]")
        sys.exit(1)
    address = sys.argv[1]
    city = sys.argv[2] if len(sys.argv) > 2 else "Springfield"
    print(f"Greene County PlotBot DXF Generator -- {ACTIVE_STYLE}")
    print(f"   Address: {address}, {city}")
    try:
        import greene_query
        report = greene_query.generate_report(address, city)
        if "error" in report:
            print(f"Query failed: {report['error']}")
            sys.exit(1)
    except Exception as exc:
        print(f"Query failed: {exc}")
        sys.exit(1)
    result = create_plat(report)
    if result.startswith("ERROR:"):
        print(result)
        sys.exit(1)
    print(f"DXF saved: {result}")
    print(f"Scale: 1 in = {LAST_SHEET['scale']:.0f} ft")
