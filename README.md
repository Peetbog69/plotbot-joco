# PlotBot JoCo

Kansas / Johnson County survey plat generator. Feed it an address in Johnson County, Kansas; it
returns a plat sheet (DXF + PDF), a metes-and-bounds legal description, a coordinate data sheet, and
an honest self-audit against the county's 20-item filing checklist.

Built on the original PlotBot JoCo engine (live ArcGIS query at `maps.jocogov.org`), extended with
geometry preservation, geodesy, a sheet generator, and a compliance audit.

---

## Status: foundation pass. Read this before believing any output.

**The pipeline runs end to end on real county data, and the audit is designed to tell the truth.**

Current self-audit result on a real address: **11 PASS / 8 FAIL / 3 UNKNOWN** out of the county's
20 filing items plus one Article 27 extra. The failures are mostly things a machine should not fake
(no seal, no original signatures, no owner names, no tax certification). PASS is only ever emitted
when the artifact demonstrably satisfies the item.

**The one failure that matters: the boundary is not the parcel.**

The county does not publish parcel geometry anywhere public. Verified by paging the entire
`maps.jocogov.org` ArcGIS server: 40 services at root, 283 layers in `FreeData2`, and **none** of
them are parcels, zoning, land use, address points, building footprints or ownership. So the
generator falls back to the smallest containing public polygon — normally the **PLSS quarter
section**, a ~161-acre aliquot part.

That means: for now this draws a geometrically correct plat **of the wrong shape**. It is a draft
skeleton, not a survey of the tract. Every sheet says so in its notes block, and the audit reports
it as UNKNOWN rather than letting it pass.

Known open parcel sources, verified 2026-09-15:

- **City of Merriam** publishes its parcels — 4,638 polygon features, owner `cityofmerriam` on
  ArcGIS Online. Real lots with situs address, area and perimeter.
- **City of Gardner** publishes vacant parcels. **Overland Park** publishes zoning/land-use, no parcels.
- Parcel geometry in this county is a **city-by-city mosaic**, not a county fabric. Check the city's
  own ArcGIS Online account before falling back to the quarter section.

The real fix is an AIMS login (the county's ArcGIS server is token-based:
`https://maps.jocogov.org/arcgis/tokens/`, 60-minute tokens), or a `--boundary-file` with the
recorded/surveyed boundary.

---

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install ezdxf matplotlib Pillow shapely pyproj

.venv/bin/python pipeline.py "111 S Cherry St, Olathe, KS"
.venv/bin/python pipeline.py "14920 W 107th St, Lenexa, KS" --out output
```

Outputs land in `output/`: `<slug>.dxf`, `<slug>.pdf`, `<slug>_coordinate_datasheet.csv`,
`<slug>_legal_description.txt`, `<slug>_bundle.json`.

Then audit any generated bundle:

```bash
.venv/bin/python selfaudit.py output/<slug>_bundle.json
```

## What it produces

A **30" x 36"** sheet — the Johnson County Register of Deeds maximum for a recorded plat
(recording fee $32.00/page). One shared primitive list drives both the DXF and the PDF, so the two
artifacts cannot disagree.

On the sheet: title block with PLSS call and acreage; north arrow to the top, at the left, with the
numeric scale lettered under it; graphic scale bar; boundary on a heavy exterior layer with quadrant
bearings and distances on every course; monument and section-corner markers with a legend; section
vicinity map; closure panel; coordinate grid; the Article 30 flood-plain note; the dedication and
consent clause; six signature blocks; and a K.A.R. 66-6-1 seal placeholder at the correct geometry
(outer 1-5/8", inner 1-1/16").

**Deflection angles are never used** — they are prohibited on Kansas plats and boundary descriptions
(KSLS Minimum Standards §V.3). Every course carries a quadrant bearing and a stated basis of bearing.

## The legal description

Generated from the same ring as the drawing, so text and drawing cannot drift apart. It opens from a
monumented point of beginning with Northing/Easting in WKID 3419, states the basis of bearing, runs
quadrant bearings through every course, closes, states acreage in the legal description (a county
requirement, not a state one), and uses the required "shall hereafter be known as" phrasing.

## Modules

| File | What it does |
|---|---|
| `plotbot_query.py` | Live ArcGIS queries — geocode, boundary (geometry preserved), PLSS, monuments, section corners, flood, BFE, soils, watersheds, utilities |
| `geodesy.py` | Quadrant bearings, DMS formatting, courses from a ring, closure computation, shoelace area, vertex reduction |
| `platgen.py` | The sheet: builds the drawing primitives, renders DXF (ezdxf) and PDF (matplotlib) |
| `legal_description.py` | Metes-and-bounds description from the plat's own course list |
| `selfaudit.py` | Runs the county checklist against a bundle and prints PASS/FAIL/UNKNOWN with evidence and citation |
| `pipeline.py` | Wires it together from an address |
| `server.py`, `serve.py` | Simple HTTP wrapper around the original report pipeline |

## Kansas requirements this is built against

Full requirement set with citations lives in `docs/`. Summary of the three binding layers:

1. **State law** — K.S.A. 12-749/751/752 (city), 19-2961 (county), 58-2001 through 58-2011 and
   19-1434 (survey, monumentation, review, recording), 19-1207 (plat book + tax receipt).
2. **Survey standards** — K.A.R. 66-12-1 adopts the KSLS Minimum Standards by reference; K.A.R.
   66-6-1 governs the seal.
3. **Johnson County** — Zoning & Subdivision Regulations Articles 25–31, plus the Public Works /
   Register of Deeds / County Clerk 20-item filing checklist.

Where the state stops and the county begins is written down explicitly, because it is the line a
Kansas land surveyor will check first: state statute does **not** prescribe certificate wording, and
does **not** require mortgagee consent, acreage, or a floodplain notation. Those are county rules.

## Not a filing instrument

Nothing here is sealed, signed, or certified, and it must not be filed. A licensed Kansas land
surveyor must supply the boundary, the seal and the certification.

## Sources

Kansas Office of Revisor of Statutes, Kansas Legislature, KSLS Minimum Standards (Dec 2025 edition),
Johnson County Planning/PW/ROD/County Clerk documents, Kansas Geological Survey PIC-20, and 2024
Kansas Session Laws Ch. 12 (SB 424). The cited requirement set is in `references/` — state law,
KSLS/K.A.R. survey standards, the Johnson County checklist, and the gap list this build was scoped
from. `docs/` holds the same requirement set as a printable review document.