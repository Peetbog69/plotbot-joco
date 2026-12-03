# PlotBot JoCo

Smart portal for generating plats from JoCo addresses using public GIS data.

**Demonstration only. Not a legal survey or recordable plat.** Self-audit is honest about limitations (seal, signatures, real parcel boundary, taxes, etc.). Licensed surveyor required for any official work. Disclaimers are built into every output.

### Quick start
```bash
cd /root/projects/plotbot-joco
.venv/bin/python pipeline.py "some address, JoCo"
.venv/bin/python selfaudit.py test-run-joco/*_bundle.json
```

Pipeline works today. AIMS integration and web/text portal coming to ampersand.foo for the instant address-in → plat-out experience.

See the research directory for full technical details: `/root/research/aurora-plotbot-20260914/`

### Dual-county routing (Sprint 7)
PlotBot now serves two counties through one entry point:

- `plotbot_query.py` — Johnson County, KS (WKID 3419)
- `greene_query.py` / `greene_dxf.py` — Greene County / Springfield, MO (WKID 102698, US survey feet)
- `query_router.py` — detects jurisdiction from address, ZIP, or parcel ID and dispatches to the owning engine

```bash
.venv/bin/python query_router.py '111 S Cherry St, Olathe, KS'
.venv/bin/python query_router.py '3155 S FERGUSON AVE, SPRINGFIELD, 65807'
.venv/bin/python query_router.py '1247 S PLAZA AVE, SPRINGFIELD' --detect-only
.venv/bin/python test_end_to_end.py --live --output output/sprint7-results.json
```

Greene PINs are 12 digits; JoCo KUPNs are 19 digits. Ambiguous or unrecognized inputs are refused rather than guessed. Both engines remain demonstration-only: no seal, no certification, not a recordable survey.

### Mobile tract zoom + 2.1x text scaling (Sprint 9)

Two independent mobile outputs, both derived from a single render pass so text enlargement is never compounded:

- **JoCo / Greene drafted sheet** — `platgen.write_plat()` renders the sheet PDF once, rasterizes it to `{slug}_drafted.png` with `pdftoppm` at 150 dpi, then crops `{slug}_tract_zoom.png` from the fixed tract viewport (fractions L 0.19 / T 0.27 / R 0.66 / B 0.66 of the image). `mobile_text_scale()` in `platgen.py` is the single scaling authority: bearings, monuments and P.O.B. get **2.10x**; buildings, streets and adjoiners 1.75x; other text 1.65x (raw <=5.2), 1.50x (<=7.0), 1.35x above. Text halos were widened to match. The crop box is clamped and refuses degenerate images; PNG paths appear in the result only when the files actually exist, alongside a `raster` status block (`ok` / `failed` / `not_rendered`, crop box, error).
- **Greene DXF pipeline** — `pipeline.run_greene_pipeline()` writes `{slug}_zoom.png`, a 250 dpi crop of the DXF drawing window (`ZOOM_XLIM` / `ZOOM_YLIM`). The full-sheet preview and the zoom render are independent: a failed preview no longer suppresses the mobile view. The viewport is guarded against inverted or zero-area limits. Both outputs are named in the run summary, including an explicit `NOT RENDERED` verdict.

`is_greene_county()` degrades to the JoCo path on a routing error instead of crashing; the router then refuses an unknown address cleanly. Survey disclaimers are unchanged: every sheet carries the `SURVEYOR'S SEAL` placeholder and `draft — not sealed` / `not sealed — draft` markers. A licensed surveyor must still supply the boundary, seal and certification. No production vhost was touched.

Offline regression suite (9 tests, no network):

```bash
.venv/bin/python test_mobile_output.py
.venv/bin/python test_end_to_end.py          # existing dual-county suite
```
