#!/usr/bin/env python3
"""
platgen.py — Kansas / Johnson County survey plat sheet generator.

Emits the SAME sheet twice: DXF (via ezdxf) and PDF (via matplotlib), from one
shared list of drawing primitives, so the two artifacts cannot disagree.

Sheet is 30" x 36" — the Johnson County Register of Deeds maximum for a recorded
plat (JoCo checklist item 1; ROD recording fee $32.00/page, page not to exceed
30"x36").

Content mapped to the Johnson County 20-item checklist:
  1  30x36 sheet, ink-on-vellum original                 -> SHEET_W/H, BORDER
  2  sealed by a registered land surveyor                -> SEAL (K.A.R. 66-6-1)
  3  signature blocks, names lettered under signatures   -> SIGNATURES
  4  owner signatures / notarization blocks              -> SIGNATURES
  5  unique plat name + order notation                   -> TITLEBLOCK
  6  consent and agreement clause                        -> NOTES / CERTIFICATES
  7  dedication statement                                -> CERTIFICATES
  8  legal description matching the exterior (acreage,
     "shall hereafter be known as")                      -> legal_description.txt + NOTES
  9  one enclosed tract, one continuous line             -> BOUNDARY (single ring)
  10 section vicinity map with small north arrow         -> VICINITY
  11 north arrow top or left; scale under it; graphic
     scale required                                      -> NORTH_ARROW + SCALE_BAR
  12 heavy line exterior, solid street/lot, dashed ease  -> LINETYPES
  13 block numbers circled, lot numbers not              -> (lot lines not drawn this pass)
  14 bearings and dimensions of each lot and tract       -> BEARING/DISTANCE labels
  15 right-of-way width on each street                   -> (no streets this pass)
  16 adjoining plats light dashed or "unplatted"         -> ADJOINERS panel
  17 monuments at all exterior corners + legend          -> MONUMENTS + MONUMENT_LEGEND
  18 section corner reference reports                    -> CORNER_REPORT panel
  19 closure calcs / coordinate data sheet / files       -> CLOSURE panel + coord CSV
  20 taxes paid (County Clerk certification)             -> SIGNATURES / CERTIFICATES

KSLS Minimum Standards: quadrant bearings only (deflection angles PROHIBITED),
basis of bearing stated, seal per K.A.R. 66-6-1 (outer 1-5/8", inner 1-1/16"),
reference to a coordinate system states name + year + zone.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from typing import Any, Optional

import geodesy as g

SHEET_W, SHEET_H = 30.0, 36.0          # inches — JoCo max 30x36
FT_PER_INCH_CHOICES = [20, 30, 50, 100, 200]   # KSLS/JoCo: 50/100/200 typical
PLAT_NAME_DEFAULT = "AMPERSAND TRACT"

# Layer names (shared by both renderers so the DXF is self-documenting)
L_BORDER = "BORDER"
L_BOUNDARY = "BOUNDARY-EXTERIOR"
L_LOTLINE = "LOT-LINES"
L_BEARING = "BEARINGS-DISTANCES"
L_MONUMENT = "MONUMENTS"
L_SECTIONCORNER = "SECTION-CORNERS"
L_VICINITY = "VICINITY-MAP"
L_TITLE = "TITLE-BLOCK"
L_LEGEND = "LEGEND"
L_NOTES = "NOTES"
L_CERT = "CERTIFICATES"
L_SIGN = "SIGNATURES"
L_SEAL = "SURVEYOR-SEAL"
L_NORTH = "NORTH-ARROW"
L_SCALEBAR = "GRAPHIC-SCALE"
L_POB = "POINT-OF-BEGINNING"
L_GRID = "COORD-GRID"
L_BUILDING = "BUILDINGS"
L_CONTOUR = "CONTOURS"
L_ADJOINER = "ADJOINERS"
L_STREET = "STREETS"


# ── primitive ops ──────────────────────────────────────────────────

def op_line(layer, pts, lw=0.5, color="#000000", ls="-"):
    return {"op": "line", "layer": layer, "pts": [[float(p[0]), float(p[1])] for p in pts],
            "lw": lw, "color": color, "ls": ls}


def op_text(layer, xy, s, size=8.0, ha="center", va="center", rot=0.0,
            color="#000000", bold=False, style="normal"):
    return {"op": "text", "layer": layer, "xy": [float(xy[0]), float(xy[1])], "s": str(s),
            "size": size, "ha": ha, "va": va, "rot": rot, "color": color,
            "bold": bold, "style": style}


def op_circle(layer, c, r, lw=0.5, color="#000000", ls="-"):
    return {"op": "circle", "layer": layer, "c": [float(c[0]), float(c[1])],
            "r": float(r), "lw": lw, "color": color, "ls": ls}


def op_rect(layer, x, y, w, h, lw=0.5, color="#000000", ls="-"):
    return op_line(layer, [[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]],
                   lw=lw, color=color, ls=ls)


# ── scale selection ────────────────────────────────────────────────

def choose_scale(width_ft: float, height_ft: float, map_w_in: float, map_h_in: float) -> float:
    """
    Pick a scale from the survey-plat set (50/100/200 ft per inch, plus finer
    and coarser neighbours) that fits the tract in the map window with room for
    bearing/dimension text outside the boundary.
    """
    usable_w = map_w_in * 0.62
    usable_h = map_h_in * 0.62
    need = max(width_ft / usable_w, height_ft / usable_h)
    for s in FT_PER_INCH_CHOICES:
        if s >= need:
            return float(s)
    return float(math.ceil(need / 100.0) * 100)


# ── sheet builder ──────────────────────────────────────────────────

@dataclass
class PlatContext:
    """Everything the sheet needs.  Populated by pipeline.py."""
    address: str
    plat_name: str
    jurisdiction: str
    jurisdiction_type: str           # "Unincorporated" | "City"
    prepared_by: str = "PLOTBOT JOCO (AUTOMATED FOUNDATION PASS)"
    license_no: str = "(not sealed \u2014 draft)"
    date: str = ""
    crs: str = ""
    basis_of_bearing: str = ""
    str_call: str = ""               # "35-13-23"
    legal_call: str = ""             # "Section 35, Township 13S, Range 23E"
    quarter_call: str = ""
    outer_ring: list = field(default_factory=list)
    interior_rings: list = field(default_factory=list)
    courses: list = field(default_factory=list)
    closure: Optional[g.ClosureResult] = None
    acreage_sqft: float = 0.0
    monuments: list = field(default_factory=list)
    section_corners: list = field(default_factory=list)
    boundary_source: str = ""
    boundary_legal: bool = True
    flood: dict = field(default_factory=dict)
    vicinity: dict = field(default_factory=dict)
    pois: dict = field(default_factory=dict)
    pob: tuple = (0.0, 0.0)
    notes_extra: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    coord_datasheet_name: str = ""
    owner_name: str = ""
    parcel_id: str = ""
    quick_ref_id: str = ""
    kupn: str = ""
    recorded_plat_name: str = ""
    rod_book_page: str = ""
    zoning_label: str = ""
    buildings: list = field(default_factory=list)
    contours: list = field(default_factory=list)
    adjoiners: list = field(default_factory=list)
    adjoining_plats: list = field(default_factory=list)
    streets: list = field(default_factory=list)

    @property
    def acreage_text(self) -> str:
        return g.fmt_acres(self.acreage_sqft)


def _text_ops_for_title(text, xy, size, width_in, center=True, lw=0.0):
    return [op_text(L_TITLE, xy, text, size=size, ha="center" if center else "left")]


DEFAULT_NOTES = [
    "1.  BASIS OF BEARING: {basis}",
    "2.  All bearings shown are TRUE QUADRANT BEARINGS referred to the basis of bearing stated in Note 1.",
    "    Deflection angles are not shown; their use is prohibited on Kansas plats and boundary",
    "    descriptions (KSLS Minimum Standards \u00a7V.3, adopted by K.A.R. 66-12-1).",
    "3.  COORDINATE REFERENCE: {crs}.  Per 2024 SB 424 (Ch. 12), one U.S. Survey Foot = 0.3048 m exactly.",
    "    Where a PLSS description and a coordinate description conflict, the PLSS description prevails.",
    "4.  FLOOD PLAIN: The flood plains depicted on this plat are based upon the best information available",
    "    at the time this plat was prepared and recorded.  Building permit applications will be reviewed",
    "    against the flood plain information available at the time of such application.",
    "    (Johnson County Zoning & Subdivision Regulations, Article 30 \u00a75.)",
    "5.  WASTEWATER: If sanitary sewer service is not available to any lot or tract shown hereon, no",
    "    building permit shall be issued until provisions for wastewater treatment have been approved by",
    "    the Johnson County Health and Environment Department.  (Article 30 \u00a75.C.1.)",
    "6.  MONUMENTS: Monumentation is shown at every corner of the exterior boundary of this plat.  Found",
    "    and set monuments are described in the monument legend.  (K.S.A. 58-2001(a); KSLS \u00a7VI.1.)",
    "7.  EASEMENTS: Utility and drainage easements shall be a minimum of ten (10) feet in width and shall",
    "    be centered on lot lines unless otherwise shown hereon.  Non-access easements are required where",
    "    driveways fail sight-distance or access rules and across the rear line of double-frontage lots.",
    "    (Article 30.)",
    "8.  STREETS: Where streets are shown, right-of-way widths are dimensioned on each street and street",
    "    names coincide with previously named or numbered streets.  (Article 30; checklist item 15.)",
    "9.  ADJOINING PLATS: Adjoining subdivisions are shown by light dashed lines with their names and lot",
    "    and block numbers, or are marked 'UNPLATTED'.  Perimeter bearings and dimensions are to coincide",
    "    with the adjoining plats.  (Checklist item 16.)",
    "10. COORDINATE DATA SHEET: A coordinate data sheet accompanies this plat as a separate digital file,",
    "    submitted under checklist item 19 and K.S.A. 58-2004/58-2005.",
    "11. BOUNDARY SOURCE: {boundary_source}",
    "12. MINERAL RESERVATIONS: A written statement as to oil, gas and other mineral resources must",
    "    accompany this plat before recording.  A plat note is required if mineral rights were previously",
    "    severed.  (Article 27.)",
    "13. TAXES: All real estate taxes due and owing must be paid in full at the time of recording, and the",
    "    County Clerk's certification of that fact must appear hereon.  (Checklist item 20.)",
]


def build_sheet(ctx: PlatContext) -> list[dict]:
    """Return the ordered list of drawing primitives for the whole sheet.

    Layout (30\" x 36\"), so every JoCo-required panel has its own cell:

        +--------------------------------------------------------------+
        | N-arrow |         MAP WINDOW              |  VICINITY MAP    |
        | scale   |   exterior boundary, heavy      |  CERTIFICATES    |
        | seal    |   bearings + distances          |  SIGNATURES (6)  |
        +--------------------------------------------------------------+
        | TITLE BLOCK | CLOSURE PANEL |  LEGEND / MONUMENT LEGEND       |
        |                    NOTES  (flood-plain note, Art. 30 §5)      |
        +--------------------------------------------------------------+
    """
    ops: list[dict] = []

    # ── sheet border (item 1: no larger than 30"x36") ────────────
    m = 1.0
    ops.append(op_rect(L_BORDER, m, m, SHEET_W - 2 * m, SHEET_H - 2 * m, lw=1.6))
    ops.append(op_rect(L_BORDER, m + 0.12, m + 0.12,
                       SHEET_W - 2 * m - 0.24, SHEET_H - 2 * m - 0.24, lw=0.6))

    # ── zone rectangles ─────────────────────────────────────────
    LEFT_X, LEFT_W = 1.1, 3.5
    MAP_X, MAP_Y, MAP_W, MAP_H = 4.8, 11.0, 15.8, 23.7
    RGT_X, RGT_W = 20.8, 8.1
    BOT_Y = 1.1
    ops.append(op_rect("SHEET-REGIONS", MAP_X, MAP_Y, MAP_W, MAP_H, lw=0.35, color="#808080"))

    scale = 100.0
    # ── boundary ─────────────────────────────────────────────────
    ring = ctx.outer_ring
    if ring:
        x0, y0, x1, y1 = g.extents(ring)
        w_ft, h_ft = x1 - x0, y1 - y0
        scale = choose_scale(w_ft, h_ft, MAP_W, MAP_H)
        draw_w, draw_h = w_ft / scale, h_ft / scale
        ox = MAP_X + (MAP_W - draw_w) / 2.0
        oy = MAP_Y + (MAP_H - draw_h) / 2.0

        def T(p):
            return (ox + (p[0] - x0) / scale, oy + (p[1] - y0) / scale)

        def in_map(pt, margin: float = 0.25) -> bool:
            return (MAP_X + margin <= pt[0] <= MAP_X + MAP_W - margin
                    and MAP_Y + margin <= pt[1] <= MAP_Y + MAP_H - margin)

        def clip_polyline_to_map(pts, margin: float = 0.15) -> list[list[tuple[float, float]]]:
            """Keep contiguous sub-segments whose mapped points fall inside the map window."""
            segs: list[list[tuple[float, float]]] = []
            cur: list[tuple[float, float]] = []
            for p in pts:
                tp = T(p)
                if in_map(tp, margin=margin):
                    cur.append(tp)
                else:
                    if len(cur) >= 2:
                        segs.append(cur)
                    cur = []
            if len(cur) >= 2:
                segs.append(cur)
            return segs

        # ── 2-ft LiDAR contours (item 21, Secure/Plani/60) ──────
        labeled_elevs: set = set()
        for cnt in ctx.contours[:45]:
            elev = cnt.get("elev")
            is_index = (elev is not None and int(round(float(elev))) % 10 == 0)
            lw_c = 0.55 if is_index else 0.30
            col_c = "#8b6914" if is_index else "#b59b6d"
            for path in cnt.get("paths", []):
                for seg in clip_polyline_to_map(path, margin=0.20):
                    ops.append(op_line(L_CONTOUR, seg, lw=lw_c, color=col_c,
                                       ls="-" if is_index else (0, (3, 2))))
                    if elev is not None and elev not in labeled_elevs and len(seg) >= 3:
                        mid = seg[len(seg) // 2]
                        if in_map(mid, margin=0.8):
                            ops.append(op_text(L_CONTOUR, mid, f"{int(round(float(elev)))}'",
                                               size=4.4, color="#7a5908"))
                            labeled_elevs.add(elev)

        # ── adjoining parcels / subdivisions (item 16, light dashed) ─
        labeled_adj: int = 0
        for adj in ctx.adjoiners[:20]:
            aring = adj.get("ring") or []
            for seg in clip_polyline_to_map(aring, margin=0.15):
                ops.append(op_line(L_ADJOINER, seg, lw=0.45, color="#757575",
                                   ls=(0, (4, 3))))
            if labeled_adj < 8 and aring:
                cx_a, cy_a = adj.get("centroid", g.centroid(aring))
                tp_a = T((cx_a, cy_a))
                if in_map(tp_a, margin=0.9):
                    lbl = (adj.get("owner") or adj.get("prop_id") or "ADJOINING TRACT")[:24]
                    sub_lbl = (adj.get("address") or adj.get("prop_id") or "")[:22]
                    ops.append(op_text(L_ADJOINER, (tp_a[0], tp_a[1] + 0.08),
                                       lbl, size=4.4, color="#555555"))
                    if sub_lbl:
                        ops.append(op_text(L_ADJOINER, (tp_a[0], tp_a[1] - 0.08),
                                           sub_lbl, size=4.0, color="#666666"))
                    labeled_adj += 1

        # ── adjacent street centerlines & ROW widths (item 15) ───
        labeled_streets: set = set()
        for st in ctx.streets[:10]:
            sname = (st.get("name") or "").strip()
            row_w = st.get("row_width_ft") or 60
            for path in st.get("paths", []):
                for seg in clip_polyline_to_map(path, margin=0.20):
                    ops.append(op_line(L_STREET, seg, lw=0.65, color="#3a3a3a",
                                       ls=(0, (6, 2, 1, 2))))
                    if sname and sname not in labeled_streets and len(seg) >= 2:
                        p_a, p_b = seg[0], seg[-1]
                        mx_s = (p_a[0] + p_b[0]) / 2.0
                        my_s = (p_a[1] + p_b[1]) / 2.0
                        if in_map((mx_s, my_s), margin=0.8):
                            rot_s = math.degrees(math.atan2(p_b[1] - p_a[1], p_b[0] - p_a[0]))
                            if rot_s > 90 or rot_s < -90:
                                rot_s += 180
                            ops.append(op_text(
                                L_STREET, (mx_s, my_s + 0.14),
                                f"{sname} ({row_w}' R/W)",
                                size=5.4, rot=rot_s, color="#222222", bold=True
                            ))
                            labeled_streets.add(sname)

        # ── building footprints on tract (Secure/Parcels/11) ────
        for bldg in ctx.buildings[:10]:
            bring = bldg.get("ring") or []
            if not bring:
                continue
            tbpts = [T(p) for p in bring]
            if all(in_map(p, margin=0.15) for p in tbpts):
                ops.append(op_line(L_BUILDING, tbpts, lw=0.9, color="#1f4e78"))
                bc = T(bldg.get("centroid") or g.centroid(bring))
                bname = (bldg.get("name") or "BLDG")[:22]
                gelev = bldg.get("ground_elev_ft")
                bht = bldg.get("height_ft")
                ops.append(op_text(L_BUILDING, (bc[0], bc[1] + 0.08),
                                   bname, size=4.6, color="#1f4e78", bold=True))
                if gelev:
                    sub_b = f"FF/Grnd {gelev:.1f}'" + (f" | Ht {bht:.1f}'" if bht else "")
                    ops.append(op_text(L_BUILDING, (bc[0], bc[1] - 0.09),
                                       sub_b, size=4.1, color="#1f4e78"))

        tpts = [T(p) for p in ring]
        # exterior boundary: DARK HEAVY CONTINUOUS line (item 12), one ring (item 9)
        ops.append(op_line(L_BOUNDARY, tpts, lw=2.4, color="#000000"))
        for r in ctx.interior_rings:
            ops.append(op_line(L_LOTLINE, [T(p) for p in r], lw=0.7, ls=(0, (5, 3))))

        # ── bearings + distances on each course (item 14) ────────
        for c in ctx.courses:
            p1, p2 = T((c.x1, c.y1)), T((c.x2, c.y2))
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            vx, vy = p2[0] - p1[0], p2[1] - p1[1]
            ln = math.hypot(vx, vy) or 1.0
            nx, ny = -vy / ln, vx / ln
            rot = math.degrees(math.atan2(vy, vx))
            if rot > 90 or rot < -90:
                rot += 180
            off = 0.32
            ops.append(op_text(L_BEARING, (mx + nx * off, my + ny * off + 0.11),
                               c.bearing, size=7.0, rot=rot))
            ops.append(op_text(L_BEARING, (mx + nx * off, my + ny * off - 0.11),
                               g.fmt_distance(c.distance), size=7.0, rot=rot))

        # ── point of beginning (item 8: shown on the drawing) ────
        px, py = T(ctx.pob)
        nearest = min(tpts, key=lambda p: math.hypot(p[0] - px, p[1] - py))
        ops.append(op_circle(L_POB, nearest, 0.16, lw=1.2))
        ops.append(op_text(L_POB, (nearest[0] - 0.26, nearest[1] + 0.28), "P.O.B.",
                           size=7.5, ha="right", bold=True))

        # ── monuments at EVERY exterior corner (item 17) ─────────
        corners_only = tpts[:-1] if len(tpts) > 1 else tpts
        for i, p in enumerate(corners_only):
            ops.append(op_circle(L_MONUMENT, p, 0.085, lw=0.9))
            ops.append(op_text(L_MONUMENT, (p[0] + 0.15, p[1] - 0.22), f"M{i+1}",
                               size=5.4, ha="left"))

        # ── section corners plotted (layer 237) ──────────────────
        for sc in ctx.section_corners:
            sx, sy = sc.get("x"), sc.get("y")
            if sx is None or sy is None:
                continue
            if not (x0 <= sx <= x1 and y0 <= sy <= y1):
                continue
            sp = T((sx, sy))
            ops.append(op_circle(L_SECTIONCORNER, sp, 0.13, lw=1.0, color="#b00000"))
            ops.append(op_line(L_SECTIONCORNER,
                               [[sp[0] - 0.22, sp[1]], [sp[0] + 0.22, sp[1]]],
                               lw=1.0, color="#b00000"))
            ops.append(op_line(L_SECTIONCORNER,
                               [[sp[0], sp[1] - 0.22], [sp[0], sp[1] + 0.22]],
                               lw=1.0, color="#b00000"))
            ops.append(op_text(L_SECTIONCORNER, (sp[0] + 0.26, sp[1] + 0.20),
                               str(sc.get("Coordinate", "SC"))[:18], size=5.2,
                               ha="left", color="#b00000"))

        # coordinate grid ticks around the map window
        ops.extend(_coord_frame(MAP_X, MAP_Y, MAP_W, MAP_H, x0, y0, x1, y1, scale))
    else:
        ops.append(op_text("SHEET-REGIONS", (MAP_X + MAP_W / 2, MAP_Y + MAP_H / 2),
                           "NO BOUNDARY GEOMETRY RETURNED", size=14, bold=True))

    # ── left strip: north arrow, scale note, graphic scale, seal ─
    ops.extend(_north_arrow(LEFT_X + LEFT_W / 2, 32.2, size=1.5))
    ops.append(op_text(L_NORTH, (LEFT_X + LEFT_W / 2, 30.15), "NORTH",
                       size=9, bold=True))
    ops.append(op_text(L_SCALEBAR, (LEFT_X + LEFT_W / 2, 29.75),
                       f'SCALE: 1" = {int(scale)}\'', size=9.5, bold=True))
    ops.append(op_text(L_SCALEBAR, (LEFT_X + LEFT_W / 2, 29.45),
                       "shown under the north", size=5.0))
    ops.append(op_text(L_SCALEBAR, (LEFT_X + LEFT_W / 2, 29.25),
                       "arrow per item 11", size=5.0))
    ops.extend(_graphic_scale(LEFT_X + LEFT_W / 2 - 1.35, 27.6, scale, width_in=2.7))
    ops.append(op_text(L_SCALEBAR, (LEFT_X + LEFT_W / 2, 26.95), "GRAPHIC SCALE (FEET)",
                       size=5.6))
    ops.extend(_basis_note(ctx, LEFT_X, 24.2, LEFT_W, 2.2))
    ops.extend(_seal_placeholder(LEFT_X + LEFT_W / 2, 21.0))
    ops.append(op_text(L_SEAL, (LEFT_X + LEFT_W / 2, 18.9), "SURVEYOR'S SEAL", size=5.4,
                       bold=True))
    ops.append(op_text(L_SEAL, (LEFT_X + LEFT_W / 2, 18.7), "K.A.R. 66-6-1", size=4.8))
    ops.append(op_text(L_SEAL, (LEFT_X + LEFT_W / 2, 18.5), "outer 1-5/8\", inner 1-1/16\"",
                       size=4.4))
    ops.append(op_text(L_SEAL, (LEFT_X + LEFT_W / 2, 18.25), "(draft \u2014 not sealed)", size=4.4))
    ops.append(op_text(L_NOTES, (LEFT_X, 17.6), "TRACT DATA", size=6.4, ha="left", bold=True))
    _ty = 17.25
    tract_rows = [
        ("Parcel ID", f"{ctx.parcel_id} ({ctx.quick_ref_id})" if ctx.parcel_id else "n/a"),
        ("Record Owner", ctx.owner_name or "n/a"),
        ("Zoning", ctx.zoning_label or "n/a"),
        ("Rec. Plat", f"{ctx.recorded_plat_name} {ctx.rod_book_page}".strip() or "n/a"),
        ("Acreage", ctx.acreage_text),
        ("Courses", str(len(ctx.courses))),
        ("Perimeter", f"{ctx.closure.perimeter:,.1f} ft" if ctx.closure else "n/a"),
        ("Precision", ctx.closure.precision_text if ctx.closure else "n/a"),
        ("P.O.B.", f"N {ctx.pob[1]:,.1f} / E {ctx.pob[0]:,.1f}"),
        ("Quadrant", ctx.quarter_call or "n/a"),
        ("Map series", ctx.str_call or "n/a"),
    ]
    for k, v in tract_rows:
        ops.append(op_text(L_NOTES, (LEFT_X, _ty), k, size=4.6, ha="left"))
        ops.append(op_text(L_NOTES, (LEFT_X + 1.05, _ty), str(v)[:25], size=4.6, ha="left",
                           bold=True))
        _ty -= 0.21
    ops.append(op_text(L_NOTES, (LEFT_X, _ty - 0.10), "Boundary source:", size=4.6, ha="left"))
    for i, chunk in enumerate(_wrap(ctx.boundary_source or "n/a", 30)[:4]):
        ops.append(op_text(L_NOTES, (LEFT_X, _ty - 0.30 - i * 0.18), chunk, size=4.4,
                           ha="left"))

    # ── right column ─────────────────────────────────────────────
    ops.extend(_vicinity(ctx, RGT_X, 27.5, RGT_W, 7.2))
    ops.extend(_certificate_blocks(ctx, RGT_X, 20.4, RGT_W, 6.9))
    ops.extend(_signature_blocks(ctx, RGT_X, 11.1, RGT_W, 9.0))

    # ── bottom band ──────────────────────────────────────────────
    ops.extend(_title_block(ctx, 1.3, BOT_Y + 0.2, 9.6, 5.6))
    ops.extend(_closure_panel(ctx, 11.1, BOT_Y + 0.2, 8.6, 5.6))
    ops.extend(_legend_panel(ctx, 19.9, BOT_Y + 0.2, 8.2, 5.6))
    ops.extend(_notes_panel(ctx, 1.3, 7.2, 26.8, 3.5))

    return ops


def _wrap(text: str, width: int) -> list[str]:
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def _basis_note(ctx, x, y, w, h):
    """Item 8 / KSLS §II: the basis of bearing must be STATED."""
    ops = [op_rect(L_NOTES, x, y, w, h, lw=0.7)]
    ops.append(op_text(L_NOTES, (x + w / 2, y + h - 0.22), "BASIS OF BEARING",
                       size=6.2, bold=True))
    txt = ctx.basis_of_bearing or "NOT ESTABLISHED"
    for i, chunk in enumerate(_wrap(txt, 34)[:5]):
        ops.append(op_text(L_NOTES, (x + 0.10, y + h - 0.46 - i * 0.20), chunk,
                           size=4.7, ha="left"))
    for i, chunk in enumerate(_wrap(ctx.crs, 34)[:4]):
        ops.append(op_text(L_NOTES, (x + 0.10, y + h - 1.28 - i * 0.20), chunk,
                           size=4.6, ha="left"))
    return ops


def _seal_placeholder(cx, cy):
    """K.A.R. 66-6-1 seal geometry: outer 1-5/8 in, inner 1-1/16 in."""
    return [
        op_circle(L_SEAL, (cx, cy), 1.625 / 2.0, lw=1.0),
        op_circle(L_SEAL, (cx, cy), 1.0625 / 2.0, lw=0.8),
        op_text(L_SEAL, (cx, cy + 0.62), "LICENSED", size=4.6),
        op_text(L_SEAL, (cx, cy - 0.62), "KANSAS", size=4.6),
        op_text(L_SEAL, (cx, cy + 0.16), "(name)", size=4.4),
        op_text(L_SEAL, (cx, cy), "NO. ______", size=4.6),
        op_text(L_SEAL, (cx, cy - 0.22), "(profession)", size=4.4),
        op_text(L_SEAL, (cx, cy + 0.85), "\u2014\u2014\u2014  signature  \u2014\u2014\u2014", size=4.0),
        op_text(L_SEAL, (cx, cy - 0.85), "date", size=4.0),
    ]


# ── sub-artists ────────────────────────────────────────────────────

def _north_arrow(cx, cy, size=2.0):
    ops = []
    h = size
    w = size * 0.36
    # stylised compass: filled-ish triangle split black/white + circle
    ops.append(op_circle(L_NORTH, (cx, cy), h * 0.62, lw=0.8))
    ops.append(op_line(L_NORTH, [[cx, cy + h], [cx - w, cy - h * 0.45],
                                 [cx, cy - h * 0.1], [cx + w, cy - h * 0.45],
                                 [cx, cy + h]], lw=1.0))
    ops.append(op_line(L_NORTH, [[cx, cy + h], [cx, cy - h * 0.1]], lw=0.7))
    ops.append(op_text(L_NORTH, (cx, cy + h + 0.22), "N", size=10, bold=True))
    return ops


def _graphic_scale(x, y, scale_ft_per_in, width_in=2.0, divisions=4):
    """Alternating black/white bar; each division = width_in*scale/divisions ft."""
    ops = []
    div_ft = (width_in * scale_ft_per_in) / divisions
    h = 0.14
    for i in range(divisions):
        xa = x + i * (width_in / divisions)
        xb = xa + width_in / divisions
        if i % 2 == 0:
            ops.append(op_line(L_SCALEBAR, [[xa, y], [xb, y], [xb, y + h], [xa, y + h], [xa, y]],
                               lw=0.6))
            # hatch the filled division
            for k in range(1, 8):
                yy = y + h * k / 8.0
                ops.append(op_line(L_SCALEBAR, [[xa, yy], [xb, yy]], lw=0.25))
        else:
            ops.append(op_rect(L_SCALEBAR, xa, y, xb - xa, h, lw=0.6))
        ops.append(op_text(L_SCALEBAR, (xa, y - 0.16), f"{int(i*div_ft)}", size=5.5))
    ops.append(op_text(L_SCALEBAR, (x + width_in, y - 0.16), f"{int(width_in*scale_ft_per_in)}",
                       size=5.5))
    return ops


def _vicinity(ctx: PlatContext, x, y, w, h):
    """
    Section vicinity map — section/township/range with a small north arrow.
    Vector geometry from the public PLSS layers (245 sections, 246 quarters),
    which is the same source the JoCo checklist item 10 asks for.
    """
    ops = [op_rect(L_VICINITY, x, y, w, h, lw=0.8)]
    ops.append(op_text(L_VICINITY, (x + w / 2, y + h - 0.22), "VICINITY MAP",
                       size=8.5, bold=True))
    ops.append(op_text(L_VICINITY, (x + w / 2, y + h - 0.50),
                       ctx.legal_call or ctx.str_call, size=6.2))

    # inner drawing area
    ix, iy, iw, ih = x + 0.35, y + 1.15, w - 0.7, h - 1.9
    section_ring = (ctx.vicinity or {}).get("section_ring") or []
    quarter_ring = (ctx.vicinity or {}).get("quarter_ring") or []
    twp_ring = (ctx.vicinity or {}).get("twp_ring") or []

    all_pts = []
    for r in (section_ring, quarter_ring, twp_ring):
        all_pts.extend(r)
    if all_pts:
        xs = [p[0] for p in all_pts]
        ys = [p[1] for p in all_pts]
        vx0, vy0, vx1, vy1 = min(xs), min(ys), max(xs), max(ys)
        vw, vh = max(vx1 - vx0, 1.0), max(vy1 - vy0, 1.0)
        s = max(vw / (iw * 0.92), vh / (ih * 0.92))
        ox = ix + (iw - vw / s) / 2.0
        oy = iy + (ih - vh / s) / 2.0

        def V(p):
            return (ox + (p[0] - vx0) / s, oy + (p[1] - vy0) / s)

        if twp_ring:
            ops.append(op_line(L_VICINITY, [V(p) for p in twp_ring], lw=0.4,
                               ls=(0, (2, 2)), color="#909090"))
        if section_ring:
            ops.append(op_line(L_VICINITY, [V(p) for p in section_ring], lw=1.1))
            c = g.centroid(section_ring)
            ops.append(op_text(L_VICINITY, V(c), f"SEC. {ctx.vicinity.get('sec','')}",
                               size=7.0, bold=True))
        if quarter_ring:
            ops.append(op_line(L_VICINITY, [V(p) for p in quarter_ring], lw=0.7,
                               ls=(0, (4, 2)), color="#404040"))
            ops.append(op_text(L_VICINITY, V(g.centroid(quarter_ring)),
                               ctx.quarter_call or "1/4", size=6.0, color="#404040"))
        # tract marker
        if ctx.outer_ring:
            c = g.centroid(ctx.outer_ring)
            cp = V(c)
            ops.append(op_circle(L_VICINITY, cp, 0.10, lw=1.0, color="#b00000"))
            ops.append(op_line(L_VICINITY, [[cp[0] - 0.3, cp[1]], [cp[0] + 0.3, cp[1]]],
                               lw=0.8, color="#b00000"))
            ops.append(op_line(L_VICINITY, [[cp[0], cp[1] - 0.3], [cp[0], cp[1] + 0.3]],
                               lw=0.8, color="#b00000"))
            ops.append(op_text(L_VICINITY, (cp[0], cp[1] - 0.45), "TRACT", size=5.6,
                               color="#b00000"))
    else:
        ops.append(op_text(L_VICINITY, (x + w / 2, y + h / 2),
                           "PLSS geometry unavailable", size=6.0))

    # small north arrow, required by item 10
    nx, ny = x + 0.55, y + 0.65
    ops.append(op_line(L_VICINITY, [[nx, ny - 0.32], [nx, ny + 0.32]], lw=0.9))
    ops.append(op_line(L_VICINITY, [[nx, ny + 0.32], [nx - 0.10, ny + 0.12]], lw=0.9))
    ops.append(op_line(L_VICINITY, [[nx, ny + 0.32], [nx + 0.10, ny + 0.12]], lw=0.9))
    ops.append(op_text(L_VICINITY, (nx, ny + 0.48), "N", size=6.0, bold=True))
    ops.append(op_text(L_VICINITY, (x + 0.35, y + 0.16),
                       "Not to scale", size=5.0, ha="left"))
    return ops


def _coord_frame(map_x, map_y, map_w, map_h, x0, y0, x1, y1, scale):
    """State-plane coordinate ticks around the map window."""
    ops = []
    step = 500.0 * max(1.0, round(scale / 100.0))
    nx = math.floor(x0 / step) * step
    while nx <= x1:
        px = map_x + (map_w - (x1 - x0) / scale) / 2 + (nx - x0) / scale
        if map_x <= px <= map_x + map_w:
            ops.append(op_line(L_GRID, [[px, map_y], [px, map_y - 0.18]], lw=0.4))
            ops.append(op_text(L_GRID, (px, map_y - 0.36), f"E {int(nx):,}", size=5.0, rot=0))
        nx += step
    ny = math.floor(y0 / step) * step
    while ny <= y1:
        py = map_y + (map_h - (y1 - y0) / scale) / 2 + (ny - y0) / scale
        if map_y <= py <= map_y + map_h:
            ops.append(op_line(L_GRID, [[map_x, py], [map_x - 0.18, py]], lw=0.4))
            ops.append(op_text(L_GRID, (map_x - 0.24, py), f"N {int(ny):,}", size=5.0,
                               ha="right", rot=90))
        ny += step
    ops.append(op_text(L_GRID, (map_x, map_y + map_h + 0.28),
                       f"COORDINATE GRID TICKS \u2014 {CRS_SHORT}", size=5.4, ha="left"))
    return ops


CRS_SHORT = ("Kansas State Plane, North Zone (FIPS 1501), NAD83, "
             "U.S. Survey Feet \u2014 WKID/EPSG 3419")


def _title_block(ctx, x, y, w, h):
    ops = [op_rect(L_TITLE, x, y, w, h, lw=1.2)]
    ops.append(op_line(L_TITLE, [[x, y + h - 1.55], [x + w, y + h - 1.55]], lw=0.7))
    ops.append(op_line(L_TITLE, [[x, y + h - 2.55], [x + w, y + h - 2.55]], lw=0.7))
    ops.append(op_line(L_TITLE, [[x, y + h - 3.75], [x + w, y + h - 3.75]], lw=0.7))

    ops.append(op_text(L_TITLE, (x + w / 2, y + h - 0.42), "FINAL PLAT", size=13, bold=True))
    ops.append(op_text(L_TITLE, (x + w / 2, y + h - 0.95), "FINAL SUBDIVISION PLAT", size=7.5))
    ops.append(op_text(L_TITLE, (x + w / 2, y + h - 1.98), ctx.plat_name, size=11.5, bold=True))
    ops.append(op_text(L_TITLE, (x + w / 2, y + h - 2.32), "(Plat name must be unique \u2014 item 5)",
                       size=5.2))
    rows = [
        ("LOCATION:", ctx.address),
        ("JURISDICTION:", ctx.jurisdiction),
        ("PLSS:", f"{ctx.legal_call}  [{ctx.str_call}]"),
        ("TRACT ACREAGE:", ctx.acreage_text),
        ("COORDINATE SYSTEM:", CRS_SHORT),
        ("PREPARED BY:", ctx.prepared_by),
        ("SURVEYOR LIC. NO.:", ctx.license_no),
        ("DATE:", ctx.date),
    ]
    yy = y + h - 2.95
    for label, val in rows:
        ops.append(op_text(L_TITLE, (x + 0.14, yy), label, size=5.6, ha="left", bold=True))
        ops.append(op_text(L_TITLE, (x + 1.75, yy), str(val)[:88], size=5.6, ha="left"))
        yy -= 0.30
    ops.append(op_text(L_TITLE, (x + 0.14, y + 0.16),
                       f"Sheet 1 of 1   \u2022   30\" x 36\" (JoCo item 1)   \u2022   "
                       f"Tract = one enclosed tract, one continuous line (item 9)",
                       size=5.0, ha="left"))
    return ops


def _closure_panel(ctx, x, y, w, h):
    ops = [op_rect(L_CERT, x, y, w, h, lw=1.0)]
    ops.append(op_text(L_CERT, (x + w / 2, y + h - 0.26),
                       "BOUNDARY CLOSURE  (checklist item 19 / K.S.A. 58-2004\u201358-2005)",
                       size=7.0, bold=True))
    ops.append(op_line(L_CERT, [[x, y + h - 0.46], [x + w, y + h - 0.46]], lw=0.5))
    c = ctx.closure
    lines = []
    if c:
        lines = [
            ("Number of courses", f"{len(ctx.courses)}"),
            ("Perimeter", f"{c.perimeter:,.2f} ft"),
            ("\u03a3 Latitudes (N\u2013S)", f"{c.sum_lat:+,.4f} ft"),
            ("\u03a3 Departures (E\u2013W)", f"{c.sum_dep:+,.4f} ft"),
            ("Linear error of closure", f"{c.lec:,.4f} ft"),
            ("Precision", c.precision_text),
            ("Closes within tolerance", "YES" if c.closes else "NO"),
            ("KSLS \u00a7VIII tol. (P/10,000 + 0.10')", f"{c.tolerance_ft:,.4f} ft"),
            ("KSLS precision met", "YES" if c.ksls_ok else "NO"),
        ]
    else:
        lines = [("Closure", "NOT COMPUTED")]
    yy = y + h - 0.72
    for k, v in lines:
        ops.append(op_text(L_CERT, (x + 0.14, yy), k, size=5.6, ha="left"))
        ops.append(op_text(L_CERT, (x + w - 0.14, yy), v, size=5.6, ha="right", bold=True))
        yy -= 0.285
    ops.append(op_line(L_CERT, [[x, yy + 0.12], [x + w, yy + 0.12]], lw=0.4))
    ops.append(op_text(L_CERT, (x + 0.14, yy - 0.08),
                       "Acreage (shoelace, WKID 3419)", size=5.6, ha="left"))
    ops.append(op_text(L_CERT, (x + w - 0.14, yy - 0.08), ctx.acreage_text, size=5.6,
                       ha="right", bold=True))
    ops.append(op_text(L_CERT, (x + 0.14, yy - 0.34),
                       f"SQ FT: {ctx.acreage_sqft:,.2f}", size=5.2, ha="left"))
    ops.append(op_text(L_CERT, (x + 0.14, yy - 0.58),
                       "Coordinate data sheet: " + (ctx.coord_datasheet_name or "see attachments"),
                       size=5.0, ha="left"))
    ops.append(op_text(L_CERT, (x + 0.14, yy - 0.82),
                       "Corner reference reports (<1 yr old) for every section, quarter and",
                       size=5.0, ha="left"))
    ops.append(op_text(L_CERT, (x + 0.14, yy - 1.02),
                       "center corner shown or described must go to Public Works (item 18).",
                       size=5.0, ha="left"))
    return ops


def _legend_panel(ctx, x, y, w, h):
    ops = [op_rect(L_LEGEND, x, y, w, h, lw=1.0)]
    ops.append(op_text(L_LEGEND, (x + w / 2, y + h - 0.24),
                       "LEGEND / MONUMENT LEGEND", size=7.0, bold=True))
    ops.append(op_line(L_LEGEND, [[x, y + h - 0.44], [x + w, y + h - 0.44]], lw=0.5))
    yy = y + h - 0.70
    # line types
    samples = [
        (L_BOUNDARY, "Exterior boundary \u2014 dark heavy line (item 12)"),
        (L_LOTLINE, "Easement / setback / adjoining \u2014 dashed (item 12)"),
    ]
    for layer, label in samples:
        ls = (0, (5, 3)) if layer == L_LOTLINE else "-"
        lw = 2.4 if layer == L_BOUNDARY else 0.7
        ops.append(op_line(layer, [[x + 0.16, yy], [x + 0.72, yy]], lw=lw, ls=ls))
        ops.append(op_text(L_LEGEND, (x + 0.82, yy), label, size=5.2, ha="left"))
        yy -= 0.30

    # monument legends
    rows = []
    for i, m in enumerate(ctx.monuments[:4]):
        rows.append((f"M{i+1}", m.get("description", "")))
    if not rows:
        rows.append(("\u2014", "No monuments returned by layer 236 in the search radius."))
    for tag, desc in rows:
        ops.append(op_circle(L_LEGEND, (x + 0.44, yy), 0.085, lw=0.9))
        ops.append(op_text(L_LEGEND, (x + 0.16, yy), tag, size=5.2, ha="left"))
        ops.append(op_text(L_LEGEND, (x + 0.82, yy), str(desc)[:46], size=4.8, ha="left"))
        yy -= 0.34

    ops.append(op_line(L_LEGEND, [[x, yy + 0.14], [x + w, yy + 0.14]], lw=0.4))
    yy -= 0.05
    ops.append(op_text(L_LEGEND, (x + 0.16, yy), "Section corner (layer 237):", size=5.2,
                       ha="left"))
    yy -= 0.28
    ops.append(op_circle(L_LEGEND, (x + 0.44, yy), 0.13, lw=1.0, color="#b00000"))
    ops.append(op_text(L_LEGEND, (x + 0.82, yy),
                       f"{len(ctx.section_corners)} found within 2,640 ft", size=4.8, ha="left"))
    yy -= 0.34
    ops.append(op_text(L_LEGEND, (x + 0.16, yy), "P.O.B. \u2014 point of beginning", size=5.2,
                       ha="left"))
    yy -= 0.28
    ops.append(op_circle(L_LEGEND, (x + 0.44, yy), 0.16, lw=1.2))
    yy -= 0.36
    ops.append(op_text(L_LEGEND, (x + 0.16, yy),
                       "MONUMENT SPEC (KSLS \u00a7VI.1): metallic bar or pipe detectable by",
                       size=4.8, ha="left"))
    yy -= 0.22
    ops.append(op_text(L_LEGEND, (x + 0.16, yy),
                       "magnetic locator; \u2265 1/2\" dia., \u2265 24\" long; cap stamped with the",
                       size=4.8, ha="left"))
    yy -= 0.22
    ops.append(op_text(L_LEGEND, (x + 0.16, yy),
                       "surveyor's registration number.  Set at EVERY exterior corner.",
                       size=4.8, ha="left"))
    return ops


def _notes_panel(ctx, x, y, w, h):
    ops = [op_rect(L_NOTES, x, y, w, h, lw=0.9)]
    ops.append(op_text(L_NOTES, (x + 0.14, y + h - 0.22), "NOTES", size=7.0, ha="left",
                       bold=True))
    basis = ctx.basis_of_bearing or "see Note 2 (basis of bearing not yet established)"
    bsrc = ctx.boundary_source or "not recorded"
    ops.append(op_line(L_NOTES, [[x, y + h - 0.40], [x + w, y + h - 0.40]], lw=0.5))
    yy = y + h - 0.62
    for raw in DEFAULT_NOTES + list(ctx.notes_extra):
        txt = raw.replace("{basis}", basis).replace("{crs}", CRS_SHORT) \
                 .replace("{boundary_source}", bsrc)
        ops.append(op_text(L_NOTES, (x + 0.14, yy), txt.replace("\n", " "), size=4.9, ha="left"))
        yy -= 0.185
    return ops


def _certificate_blocks(ctx, x, y, w, h):
    """
    Dedication / consent statement — JoCo checklist items 6 and 7, Article 27.

    Article 27 requires the dedication statement to state at minimum that the
    plat (1) was submitted before the Zoning Board, (2) was approved by the
    Board, and (3) that land dedicated for public purposes has been accepted by
    the Board.
    """
    ops = [op_rect(L_CERT, x, y, w, h, lw=1.0)]
    ops.append(op_text(L_CERT, (x + w / 2, y + h - 0.24),
                       "DEDICATION AND CONSENT", size=7.5, bold=True))
    ops.append(op_line(L_CERT, [[x, y + h - 0.44], [x + w, y + h - 0.44]], lw=0.5))
    body = [
        "The undersigned, being the owner(s) of the land described on this plat,",
        "does hereby dedicate to the public the rights-of-way, easements, streets,",
        "alleys, access control and other public areas shown hereon and not",
        "previously dedicated, and does hereby consent to and agree to the",
        "platting of the within tract as shown hereon.  (Item 6 \u2014 consent and",
        "agreement clause; Item 7 \u2014 statement of dedication.)",
        "",
        "This plat was submitted before the Johnson County Zoning Board; it was",
        "approved by the Board; and the land dedicated for public purposes has",
        "been accepted by the Board.  (Article 27.)",
        "",
        "No exceptions are taken in the legal description of this plat.  The legal",
        "description must match the exterior boundary of this drawing exactly.",
        "(Checklist item 8.)",
    ]
    yy = y + h - 0.68
    for line in body:
        ops.append(op_text(L_CERT, (x + 0.12, yy), line, size=4.7, ha="left"))
        yy -= 0.205
    yy -= 0.10
    ops.append(op_line(L_CERT, [[x + 0.12, yy], [x + w - 0.12, yy]], lw=0.4))
    yy -= 0.22
    ops.append(op_text(L_CERT, (x + 0.12, yy),
                       "TRANSMITTAL (Article 27): 15 paper copies + 1 reduced copy",
                       size=4.6, ha="left"))
    yy -= 0.20
    ops.append(op_text(L_CERT, (x + 0.12, yy),
                       "no larger than 11\" x 17\" to the Zoning Administrator;",
                       size=4.6, ha="left"))
    yy -= 0.20
    ops.append(op_text(L_CERT, (x + 0.12, yy),
                       "application material at least 45 days before the hearing.",
                       size=4.6, ha="left"))
    return ops


# JoCo Article 27: signature spaces required for exactly these six parties.
SIGNATORIES = [
    ("OWNER(S)", ["Name (printed): __________________________",
                  "Signature: ___________________________",
                  "Title / capacity: ____________________",
                  "STATE OF KANSAS, COUNTY OF JOHNSON",
                  "Notarized: ________________  Seal: ____"]),
    ("ZONING BOARD CHAIRPERSON", ["Name (printed): __________________________",
                                  "Signature: ___________________________",
                                  "Seal + date: _________________________"]),
    ("COUNTY ENGINEER", ["Name (printed): __________________________",
                         "Signature: ___________________________",
                         "Seal + date: _________________________",
                         "Public Works reviewing official"]),
    ("COUNTY CLERK", ["Name (printed): __________________________",
                      "Signature: ___________________________",
                      "Certification that all due or unpaid real estate",
                      "taxes are paid in full (item 20).  Seal + date: ____"]),
    ("BOARD CHAIRPERSON", ["Name (printed): __________________________",
                           "Signature: ___________________________",
                           "Seal + date: _________________________",
                           "(Board of County Commissioners)"]),
    ("LICENSED PROFESSIONAL CERTIFIED TO PREPARE FINAL PLATS",
     ["Name (lettered under signature): ____________",
      "Signature: ___________________________",
      "Kansas license no.: __________________",
      "Seal, signature and date applied across the seal",
      "per K.A.R. 66-6-1.  Date: _____________"]),
]


def _signature_blocks(ctx, x, y, w, h):
    """
    Six signature spaces required by JoCo Article 27 and checklist items 2-4, 20.
    Names must be lettered under every signature, notary included; corporate
    signers show the corporation name and titles under all signature lines
    (checklist item 3).
    """
    ops = [op_rect(L_SIGN, x, y, w, h, lw=1.0)]
    ops.append(op_text(L_SIGN, (x + w / 2, y + h - 0.22),
                       "SIGNATURE BLOCKS \u2014 ORIGINAL SIGNATURES ONLY",
                       size=6.6, bold=True))
    ops.append(op_text(L_SIGN, (x + w / 2, y + h - 0.44),
                       "(item 3: no stamps, no copies; names lettered under)",
                       size=4.5))
    ops.append(op_line(L_SIGN, [[x, y + h - 0.58], [x + w, y + h - 0.58]], lw=0.5))
    yy = y + h - 0.80
    for role, lines in SIGNATORIES:
        ops.append(op_text(L_SIGN, (x + 0.12, yy), role, size=5.0, ha="left", bold=True))
        yy -= 0.205
        for ln in lines:
            if role == "OWNER(S)" and ln.startswith("Name (printed):") and ctx.owner_name:
                ln = f"Name (printed): {ctx.owner_name}  (JoCo AIMS record owner)"
            ops.append(op_text(L_SIGN, (x + 0.16, yy), ln, size=4.4, ha="left"))
            yy -= 0.185
        yy -= 0.10
    return ops


def _scale_of(ctx: PlatContext) -> float:
    if not ctx.outer_ring:
        return 0.0
    x0, y0, x1, y1 = g.extents(ctx.outer_ring)
    return choose_scale(x1 - x0, y1 - y0, 15.8, 23.7)


# ── renderers ──────────────────────────────────────────────────────

def render_pdf(ops: list[dict], path: str, title: str = "Final Plat"):
    """Render primitives to a 30x36 in PDF via matplotlib."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle

    fig = plt.figure(figsize=(SHEET_W, SHEET_H), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, SHEET_W)
    ax.set_ylim(0, SHEET_H)
    ax.set_aspect("equal")
    ax.axis("off")

    for o in ops:
        if o["op"] == "line":
            xs = [p[0] for p in o["pts"]]
            ys = [p[1] for p in o["pts"]]
            ls = o.get("ls", "-")
            ax.plot(xs, ys, lw=o.get("lw", 0.5), color=o.get("color", "#000000"),
                    linestyle=("--" if isinstance(ls, tuple) else ls),
                    solid_capstyle="round", dash_capstyle="round")
        elif o["op"] == "circle":
            ax.add_patch(Circle(o["c"], o["r"], fill=False,
                                lw=o.get("lw", 0.5), color=o.get("color", "#000000"),
                                linestyle=("--" if isinstance(o.get("ls"), tuple) else (o.get("ls") or "-"))))
        elif o["op"] == "text":
            ax.text(o["xy"][0], o["xy"][1], o["s"],
                    fontsize=o.get("size", 8), ha=o.get("ha", "center"),
                    va=o.get("va", "center"), rotation=o.get("rot", 0),
                    color=o.get("color", "#000000"),
                    family="monospace",
                    fontweight="bold" if o.get("bold") else "normal")
    fig.savefig(path, format="pdf")
    plt.close(fig)
    return path


def render_dxf(ops: list[dict], path: str):
    """Render primitives to a DXF R2010 modelspace in inches via ezdxf."""
    import ezdxf

    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.IN
    msp = doc.modelspace()

    layers = set(o["layer"] for o in ops)
    for lname in sorted(layers):
        if lname not in doc.layers:
            doc.layers.add(lname)

    for o in ops:
        layer = o["layer"]
        if o["op"] == "line":
            msp.add_lwpolyline(o["pts"], dxfattribs={"layer": layer},
                               close=bool(o.get("closed")))
        elif o["op"] == "circle":
            msp.add_circle(o["c"], o["r"], dxfattribs={"layer": layer})
        elif o["op"] == "text":
            h = o.get("size", 8) / 72.0 * 1.0   # point size -> inches
            ha = o.get("ha", "center")
            align = {"center": ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER,
                     "left": ezdxf.enums.TextEntityAlignment.MIDDLE_LEFT,
                     "right": ezdxf.enums.TextEntityAlignment.MIDDLE_RIGHT,
                     }.get(ha, ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
            t = msp.add_text(o["s"], height=max(h, 0.04),
                             dxfattribs={"layer": layer, "rotation": o.get("rot", 0)})
            t.set_placement(o["xy"], align=align)

    doc.saveas(path)
    return path


# ── coordinate data sheet ──────────────────────────────────────────

def coordinate_datasheet(ctx: PlatContext) -> str:
    """
    Item 19 / K.S.A. 58-2004: coordinate data sheet for the exterior boundary.
    CSV: point, northing, easting, and the bearing/distance to the next point.
    """
    rows = ["Point,Northing_Y,Easting_X,Bearing_To_Next,Distance_To_Next_ft,"
            "Basis_of_Bearing,CRS,Source"]
    basis = ctx.basis_of_bearing.replace(",", ";")
    crs = CRS_SHORT
    for i, c in enumerate(ctx.courses):
        rows.append(f"{i+1},{c.y1:.4f},{c.x1:.4f},\"{c.bearing}\",{c.distance:.4f},"
                    f"\"{basis}\",\"{crs}\",\"{ctx.boundary_source}\"")
    # closing row
    if ctx.courses:
        c0 = ctx.courses[0]
        rows.append(f"{len(ctx.courses)+1},{c0.y1:.4f},{c0.x1:.4f},\"(closes)\",0.0000,"
                    f"\"{basis}\",\"{crs}\",\"{ctx.boundary_source}\"")
    return "\n".join(rows) + "\n"


def write_plat(ctx: PlatContext, outdir: str, slug: str) -> dict:
    """Build ops once, render twice.  Returns the written file paths."""
    os.makedirs(outdir, exist_ok=True)
    ops = build_sheet(ctx)
    dxf_path = os.path.join(outdir, f"{slug}.dxf")
    pdf_path = os.path.join(outdir, f"{slug}.pdf")
    json_path = os.path.join(outdir, f"{slug}_sheet_ops.json")
    coord_path = os.path.join(outdir, f"{slug}_coordinate_datasheet.csv")

    render_dxf(ops, dxf_path)
    render_pdf(ops, pdf_path)
    with open(json_path, "w") as f:
        json.dump(ops, f, indent=1, default=str)
    with open(coord_path, "w") as f:
        f.write(coordinate_datasheet(ctx))
    return {"dxf": dxf_path, "pdf": pdf_path, "ops": json_path, "coordinate_datasheet": coord_path,
            "scale": _scale_of(ctx)}
