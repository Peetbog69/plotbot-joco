#!/usr/bin/env python3
"""Render a Greene County PlotBot DXF as hand-drafted ink-on-vellum PNG/PDF.

The DXF holds the geometry. This module supplies the parts DXF has no vocabulary
for: cream vellum ground, exact non-photo-blue Ames guides, and paper halos.

ezdxf's matplotlib frontend renders TEXT as path outlines, which makes font
scaling and path_effects impossible. So text is drawn here directly from the DXF
TEXT entities with TextPolicy.IGNORE. That also makes the phone zoom genuinely
larger: font size is derived from the figure-to-data ratio, not a magic number.

  full sheet  - 24x36 in record view
  zoom        - axes clamped to the parcel inside the map window, large glyphs
"""
from __future__ import annotations

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon
import matplotlib.patheffects as pe

import ezdxf
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.config import (
    BackgroundPolicy, ColorPolicy, Configuration, LineweightPolicy, TextPolicy,
)
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

PAPER = "#f4eedb"
HALO = "#f7f2e4"
GUIDE = "#9fc4d6"
INK = "#181512"
ZOOM_FONT = 2.6          # phone-legibility bump; only map text is in this crop

# Layers whose text sits on linework and needs the heavy paper halo.
INK_TEXT_LAYERS = {
    "TEXT", "BOUNDARY", "BUILDINGS", "CONTOURS", "CONTOURS_INDEX",
    "FLOOD_ZONE", "WATERWAYS", "HATCH_45",
}
HA_VALIGN = {0: "baseline", 1: "top", 2: "center", 3: "bottom"}
HA_HALIGN = {0: "left", 1: "center", 2: "right"}


def _meta_for(dxf_path):
    path = os.path.splitext(dxf_path)[0] + ".meta.json"
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    return {"scale": 10.0, "map_in": [1, 21, 23, 32], "sheet_in": [24, 36]}


def _sheet_numbers(meta):
    s = float(meta.get("scale", 10.0))
    mx0, my0, mx1, my1 = [float(v) * s for v in meta.get("map_in", (1, 21, 23, 32))]
    pw, ph = [float(v) * s for v in meta.get("sheet_in", (24, 36))]
    return s, (mx0, my0, mx1, my1), (pw, ph)


def _zoom_box(meta, scale, map_win, paper_w):
    """Crop from the sidecar's own parcel/map numbers; no hardcoded limits."""
    mx0, my0, mx1, my1 = map_win
    px0, py0, px1, py1 = [float(v) for v in meta.get(
        "parcel_ft", (0, 0, paper_w / scale, paper_w / scale))]
    w, h = (px1 - px0), (py1 - py0)          # DXF coordinates are world feet
    cx, cy = (mx0 + mx1) / 2, (my0 + my1) / 2
    pad = 0.65 * scale                         # 0.65 sheet inches, in feet
    return (max(mx0, cx - w / 2 - pad), max(my0, cy - h / 2 - pad),
            min(mx1, cx + w / 2 + pad), min(my1, cy + h / 2 + pad))


def _draw_paper_layers(ax, doc, msp):
    """Ames guides under the ink; return HALO quads for above the ink."""
    halos = []
    for e in msp.query('SOLID[LAYER=="HALO"]'):
        pts = [(p.x, p.y) for p in e.points()]
        if len(pts) >= 3:
            halos.append(pts)
    for e in msp.query('LINE[LAYER=="AMES_GUIDE"]'):
        a, b = e.dxf.start, e.dxf.end
        ax.plot([a.x, b.x], [a.y, b.y], color=GUIDE, lw=0.55, alpha=0.85,
                solid_capstyle="round", zorder=1.0)
    for name in ("HALO", "AMES_GUIDE"):
        layer = doc.layers.get(name)
        if layer is not None:
            layer.off()
    return halos


def _draw_texts(ax, msp, fig_ratio, zoom):
    """Draw DXF TEXT as real matplotlib text so size and halo can be controlled.

    fig_ratio = figure inches per data foot; fontsize points = height_ft *
    fig_ratio * 72. On the full sheet this matches the plotted drafting height;
    on the zoom it scales up naturally because the figure spans fewer feet.
    """
    heavy = 5.0 if zoom else 3.0
    for e in msp.query("TEXT"):
        h = float(e.dxf.get("height", 1.0))
        fs = max(2.0, h * fig_ratio * 72.0 * (ZOOM_FONT if zoom else 1.0))
        layer = e.dxf.layer
        t = ax.text(
            e.dxf.insert.x, e.dxf.insert.y, e.dxf.text,
            fontsize=fs, rotation=float(e.dxf.get("rotation", 0.0)),
            ha=HA_HALIGN.get(int(e.dxf.get("halign", 1)), "center"),
            va=HA_VALIGN.get(int(e.dxf.get("valign", 2)), "center"),
            color=INK, family="DejaVu Sans", zorder=3000,
        )
        if layer in INK_TEXT_LAYERS:
            t.set_path_effects([
                pe.withStroke(linewidth=heavy, foreground=HALO, alpha=0.98),
                pe.Normal(),
            ])
        else:
            t.set_path_effects([
                pe.withStroke(linewidth=0.30, foreground=INK, alpha=0.26),
                pe.Normal(),
            ])


def render(dxf_path, out_path, zoom=False, fmt="png"):
    meta = _meta_for(dxf_path)
    scale, map_win, (pw, ph) = _sheet_numbers(meta)

    if zoom:
        zx0, zy0, zx1, zy1 = _zoom_box(meta, scale, map_win, pw)
        fig_w = 12.0
        fig_h = fig_w * (zy1 - zy0) / (zx1 - zx0)
        fig = plt.figure(figsize=(fig_w, fig_h), dpi=250)
        ax = fig.add_axes([0, 0, 1, 1], facecolor=PAPER)
        ax.set_xlim(zx0, zx1)
        ax.set_ylim(zy0, zy1)
        fig_ratio = fig_w / (zx1 - zx0)
        dpi = 250
    else:
        fig_w, fig_h = 12.0, 18.0
        fig = plt.figure(figsize=(fig_w, fig_h), dpi=200)
        ax = fig.add_axes([0, 0, 1, 1], facecolor=PAPER)
        ax.set_xlim(0, pw)
        ax.set_ylim(0, ph)
        fig_ratio = fig_w / pw
        dpi = 200
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()

    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()
    halos = _draw_paper_layers(ax, doc, msp)

    cfg = Configuration(
        background_policy=BackgroundPolicy.CUSTOM,
        custom_bg_color=PAPER,
        color_policy=ColorPolicy.BLACK,
        lineweight_policy=LineweightPolicy.ABSOLUTE,
        lineweight_scaling=1.0,
        text_policy=TextPolicy.IGNORE,
    )
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(
        msp, finalize=False)
    # Halos wipe the ink where a label crosses a line; text is drawn above them.
    for pts in halos:
        if zoom:
            mx = sum(p[0] for p in pts) / len(pts)
            my = sum(p[1] for p in pts) / len(pts)
            pts = [(mx + (x - mx) * ZOOM_FONT, my + (y - my) * ZOOM_FONT)
                   for x, y in pts]
        ax.add_patch(MplPolygon(pts, closed=True, facecolor=HALO,
                                edgecolor="none", zorder=1000))
    _draw_texts(ax, msp, fig_ratio, zoom)
    ax.set_facecolor(PAPER)

    fig.savefig(out_path, format=fmt, dpi=dpi, facecolor=PAPER, edgecolor="none")
    plt.close(fig)
    return out_path


def main():
    if len(sys.argv) < 3:
        print("usage: greene_render.py <in.dxf> <out.png> [--zoom] [--pdf <path>]")
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    zoom = "--zoom" in sys.argv
    render(src, dst, zoom=zoom)
    print(f"rendered {dst} ({'zoom' if zoom else 'full sheet'})")
    if "--pdf" in sys.argv:
        pdf = sys.argv[sys.argv.index("--pdf") + 1]
        render(src, pdf, zoom=False, fmt="pdf")
        print(f"rendered {pdf} (full sheet pdf)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
