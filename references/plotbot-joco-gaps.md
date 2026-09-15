# PlotBot JoCo — gap list against the Kansas plat requirements

Current JoCo engine: `/root/plotbot` and `/root/projects/plotbot` on vultr-1 (and a copy in the
ampersand-vultr repo). `plotbot_query.py` geocodes an address to a **point** in StatePlane feet
(WKID 3419) then fires point-intersect queries at `maps.jocogov.org/arcgis/rest/services` FreeData2
layers — flood (134/131), soils (111), monuments (236), section corners (237), PLSS (245/246),
watersheds (112/113), utilities (26/28/29/32). `server.py` is an http.server wrapper with POST /query.

It produces an **ALTA-readiness report**. A Kansas plat is a different artifact. Known gaps:

## 1. It has no plat sheet at all

The JoCo tree has no DXF/PDF generator (the Greene fork has `greene_dxf.py`; Photon's
`plotbot_dxf.py` is referenced but is not on amp2 or vultr-1). Nothing today emits: scale (50/100/200'
per inch), north arrow pointing top or left, graphic scale, scale note under the north arrow,
vicinity map with section/township/range, legend, title block, dedication statements, or the six
signature blocks JoCo requires (owner, Zoning Board chair, County Engineer, County Clerk, Board Chair,
preparer).

## 2. Geometry is thrown away

Every query sets `returnGeometry: false`. The result is point-in-polygon attributes with no boundary,
so the engine cannot draw bearings and dimensions, cannot close a boundary, and cannot produce the
legal description. The Greene fork fixed exactly this (`_extract_features()` preserves geometry) —
port that pattern back. Note the Greene README's own framing: the JoCo original "used geocode extent
rectangles for boundaries."

## 3. Closure and coordinate deliverables

K.S.A. 58-2004/58-2005 require closure calculations of the exterior boundary and interior lots, plus
a coordinate data sheet or equivalent digital file, and corner reference reports less than one year
old. JoCo checklist items 18 and 19 require section corner reference reports for every section,
quarter and center corner shown or described, and closure calcs / coordinate data sheet / digital
drawing files. None of this exists in the code today.

## 4. Legal description generator

Requirements it must satisfy: metes and bounds originating from a monumented corner; in unplatted
areas the POB must be a corner of an aliquot part or government lot; statement of basis of bearing;
**overall acreage**; the phrase "shall hereafter be known as (name)"; no exceptions; must match the
exterior boundary of the drawing exactly; POB shown on the drawing.

## 5. Angles, bearings, monuments

- Deflection angles are prohibited on plats and boundary descriptions — any generator must emit
  quadrant bearings or azimuths **with the basis of bearing stated**.
- Monuments must be shown at **all exterior corners** and described in the legend (size, type, cap).
  The monuments (236) and section corners (237) layers are the raw material; the legends don't exist yet.

## 6. Contours

JoCo Article 27 requires existing contours at **5 ft** intervals for all-lots-over-1-acre subdivisions
and **2 ft** where any lot is under 1 acre, related to county datum, plus two permanent bench marks
described on the drawing. No contour layer is wired. The Greene fork uses publicly available 5 ft and
10 ft LIDAR contour services — the same approach may work for JoCo, but the interval requirement is
stricter for small-lot subdivisions.

## 7. Secured layers

Parcels, zoning, landuse, address points, building footprints and imagery are **AIMS-login gated**
(`SECURED_LAYERS` in `plotbot_query.py`). Parcel geometry is the single biggest product gap: without
it, zoning and land-use context can't be reported and boundary work has no starting polygon.

## 8. Coordinate-system hygiene

WKID 3419 (NAD83 Kansas North, US survey feet) is correct for Johnson County, but 2024 SB 424
changed the foot definition to **0.3048 m exactly** and requires any coordinate reference on a plat to
state name, year and zone. KRCS zones have no published EPSG codes — don't invent them. PLSS calls
take precedence over coordinates in any conflict.

## 9. Operational facts to build against

- JoCo's process covers **unincorporated** county land only; check the address in the county locator first.
- The county does **not** review draft plats (PW, ROD and County Clerk all say so).
- **Port 8090 is already used** by the signup service — pick a free port.
- `plotbot.ampersand.foo` resolves to vultr-1 but its vhost is **not enabled**, so the domain serves the
  Ampersand marketing page. The dormant vhost points at `whitey67:8000`, offline ~28 days. Don't simply
  enable it.

## Suggested build order

1. Pick one JoCo tree as canonical; run it on a free port; stop maintaining two copies.
2. Preserve geometry in queries (port the Greene pattern) and add a parcel-boundary source.
3. Build a **plat sheet generator** (DXF or PDF) hitting the JoCo checklist items 1, 9–17.
4. Add closure calculations and a coordinate data sheet export (items 18–19, K.S.A. 58-2004).
5. Add the monument legend and corner reference report output.
6. Add the legal description generator (item 8) including acreage and the naming phrase.
7. Add a self-audit: run the 20-item checklist against a generated plat and report failures.

Anything shown to a Kansas land surveyor should carry the statute or checklist item it satisfies —
the gaps above are all traceable to a citation.
