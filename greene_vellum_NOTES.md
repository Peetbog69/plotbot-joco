# Greene County / Springfield vellum drafting port

What changed, where it lives, and how to verify it.

## Source of truth

| File | Role |
|---|---|
| `greene_dxf.py` | drafter. Paper-inch layout, `choose_scale()`, all hand-drafting as DXF entities, municipal title block, 20 CSR 2030-16 certification. |
| `greene_render.py` | vellum renderer. Cream ground, blue Ames guides, cream halos, full sheet + phone zoom from the same DXF. |
| `pipeline.py` | `run_greene_pipeline()` calls both; prints `scale`, `style`, `dxf`, `pdf`, `preview`, `mobile zoom`. |

Archived canonical copies of the two Greene modules are in
`/root/research/aurora-plotbot-20260914/raw/plotbot-ship-dir/`. Pre-vellum
snapshots are in `backup/` here and `*.pre-vellum.bak` there. The byte-identity
test in `test_end_to_end.py` covers all three deployed files.

## Style profile

`STYLES` in `greene_dxf.py` holds `greene_vellum` (active) and `joco_default`.
Switching style changes waver/tick/guide/hatch and never relaxes a compliance
item. Hallmarks:

- Cream vellum `#f4eedb`; linework `#181512`.
- Ames guides `#9fc4d6`, string-width, on `AMES_GUIDE`; hidden from the ezdxf
  frontend and painted by the renderer.
- Cream mask solids on `HALO` above the ink, below the text.
- Draftsman corner ticks on every ruled panel; sub-0.5 pt pen waver on ink lines.
- 45-degree hatch on subject structures; adjoiners dashed and ghosted `(ADJ.)`.
- Course callouts split along the segment normal: bearing at `mid + n*off`,
  distance at `mid - n*off`, each with a halo.
- Graphic scale: one division = one inch = `SCALE` feet, so the ticks are round.
- Scale is chosen from `(20,30,50)` — the brief permits only `1"=20', 30', or
  50'`. `choose_scale()` still fills up to 86% of the 22x11 in map window, so
  Ferguson (parcel 182.73 x 72.93 ft) now drafts at `1 in = 20 ft`; the phone
  zoom crop keeps those glyphs large. The graphic scale bar stays round
  (one division = one inch = the stated feet-per-inch).

## Verification (3155 S Ferguson Ave, 11/21/2026)

Live pipeline run as `robert2-agent`, from this repo:

```
.venv/bin/python pipeline.py "3155 S Ferguson Ave, Springfield, MO 65807"
```

- PIN 881802302027, owner GRAY, JAMES DOUGLAS, 1 parcel, 6 buildings,
  16 index contours, Zone X outside SFHA, zoning R-SF.
- 307 DXF entities: 78 hatch lines, 33 Ames guides, 21 halo solids, 56 draftsman
  ticks; the 72-vertex boundary polyline is the pen-waver subdivision.
- Fresh verification render (scale-ladder fix, `output/verify_vellum_20261121/`):
  full sheet 2400x3600 PNG, phone zoom 3000x1421 PNG, PDF 749 KB, DXF 159 KB.
  Scale is now `1 in = 20 ft` (brief permits only 20/30/50). Zoom ink bbox covers
  the parcel; every bearing/distance incl. seconds legible with halos; no fused
  or truncated text; title block shows the James Gray PLS placeholder, no seal,
  no Schlagel anywhere in the live drafter or the rendered DXF.
- `test_end_to_end.py` 11 tests, 0 failures, 4 skipped; `test_mobile_output.py`
  9 tests OK.

## Known limits (honest, not cosmetic)

- Draft sheet, not an issued instrument. PLS seal/signature are placeholders;
  status line says NOT RECORDED. No monuments, USPLSS tie, adjoining deed
  references or measured closure in the public data — the certification
  template marks each as TO BE CONFIRMED / NOT VERIFIED.
- The phone zoom is a parcel-only crop; the north arrow, scale bar and title
  block live on the full sheet.
- Style was not cloned from a scanned recorded Springfield plat. Field order
  and wording follow 20 CSR 2030-16 and the office-style-cloning checklist,
  but lettering and line weights remain provisional until a vector or high-dpi
  sample of an actual Gray sheet is available.
