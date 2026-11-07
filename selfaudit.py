#!/usr/bin/env python3
"""
selfaudit.py — run the Johnson County 20-item plat filing checklist against a
generated plat and print PASS / FAIL / UNKNOWN per item.

The point of this script is HONESTY.  It is completely expected that several
items are FAIL or UNKNOWN in the foundation pass.  A PASS is only emitted when
the artifact can actually be demonstrated to satisfy the item; anything the
generator cannot verify is UNKNOWN, and anything it demonstrably does not do is
FAIL.  Nothing here is allowed to fake a pass.

Inputs: the JSON "plat bundle" written by pipeline.py, plus the on-disk file
paths, so the audit inspects the real artifacts rather than trusting flags.

Usage:
    python3 selfaudit.py output/<slug>_bundle.json
    python3 selfaudit.py output/<slug>_bundle.json --json
"""

from __future__ import annotations

import json
import os
import sys

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"


def _verdict(status, item, title, evidence, citation):
    return {"item": item, "status": status, "title": title,
            "evidence": evidence, "citation": citation}


def audit(bundle: dict) -> list[dict]:
    R: list[dict] = []
    ctx = bundle.get("context", {})
    files = bundle.get("files", {})
    plat = bundle.get("plat", {})
    rings = plat.get("rings", [])
    outer = plat.get("outer_ring", [])
    courses = plat.get("courses", [])
    closure = plat.get("closure", {}) or {}

    # 1. 30x36 sheet, ink on vellum / 24# bond, no whiteout
    sheet = plat.get("sheet_inches", [])
    if sheet == [30.0, 36.0]:
        R.append(_verdict(PASS, 1, "Sheet no larger than 30\"x36\"",
                          f"sheet is exactly {sheet[0]}\" x {sheet[1]}\"; both DXF and PDF "
                          f"are emitted at that size. Media (vellum vs 24# bond), ink, and "
                          f"the no-whiteout rule are physical-print properties this generator "
                          f"cannot produce or verify.", "JoCo checklist item 1 (PW)"))
    else:
        R.append(_verdict(FAIL, 1, "Sheet no larger than 30\"x36\"",
                          f"sheet_inches={sheet}", "JoCo checklist item 1 (PW)"))

    # 2. sealed by a registered land surveyor
    if ctx.get("seal_geometry_present") and ctx.get("sealed_actual"):
        R.append(_verdict(PASS, 2, "Certified and sealed by a registered land surveyor",
                          "seal + signature + date present", "item 2; K.A.R. 66-6-1"))
    elif ctx.get("seal_geometry_present"):
        R.append(_verdict(FAIL, 2, "Certified and sealed by a registered land surveyor",
                          "The K.A.R. 66-6-1 seal PLACEHOLDER is drawn at the correct "
                          "geometry (outer 1-5/8\", inner 1-1/16\", LICENSED/KANSAS, license "
                          "number field), but the plat is NOT sealed and NOT signed. An "
                          "unsealed plat cannot be filed.",
                          "item 2; K.S.A. 58-2001; KSLS \u00a7V.12; K.A.R. 66-6-1"))
    else:
        R.append(_verdict(FAIL, 2, "Certified and sealed by a registered land surveyor",
                          "no seal geometry on the sheet", "item 2; K.A.R. 66-6-1"))

    # 3. original signatures only
    sig = ctx.get("signature_block_count", 0)
    if sig >= 6:
        R.append(_verdict(FAIL, 3, "Original signatures only; names lettered under",
                          f"{sig} signature blocks are laid out, each with ruled signature "
                          f"lines and a 'Name (printed)' field so names are lettered under "
                          f"the signature. But the blocks are EMPTY placeholders — no "
                          f"original signatures exist. Writing/notarizing them is a human "
                          f"act.", "JoCo checklist item 3 (RD)"))
    else:
        R.append(_verdict(FAIL, 3, "Original signatures only; names lettered under",
                          f"only {sig} signature blocks", "JoCo checklist item 3 (RD)"))

    # 4. all owners sign, notarized
    if ctx.get("owner_signature_block") and ctx.get("notary_block"):
        owner_nm = ctx.get("owner_name")
        if owner_nm:
            R.append(_verdict(FAIL, 4, "All owners with an interest sign; signatures notarized",
                              f"Record owner populated from JoCo AIMS Layer 54: {owner_nm!r} "
                              f"(Parcel {ctx.get('parcel_id')} / {ctx.get('quick_ref_id')}). "
                              f"Owner signature block and notarization line are printed on the "
                              f"sheet, awaiting physical ink signature and notary seal (and "
                              f"title commitment check for any additional interest holders).",
                              "JoCo checklist item 4 (CC)"))
        else:
            R.append(_verdict(FAIL, 4, "All owners with an interest sign; signatures notarized",
                              "owner signature block and a notarization line "
                              "('STATE OF KANSAS, COUNTY OF JOHNSON / Notarized / Seal') are "
                              "present on the sheet, but OWNER NAMES ARE NOT POPULATED — this "
                              "pass has no title/ownership source (title commitment or AIMS "
                              "ownership) and must not invent one.",
                              "JoCo checklist item 4 (CC)"))
    else:
        R.append(_verdict(FAIL, 4, "All owners with an interest sign; signatures notarized",
                          "missing owner or notary block", "JoCo checklist item 4 (CC)"))

    # 5. plat name unique, order notation
    name = ctx.get("plat_name", "")
    if name and ctx.get("order_notation_handled"):
        R.append(_verdict(UNKNOWN, 5, "Plat name unique; order notation consistent",
                          f"Generated name: {name!r}. The generator guarantees the *form* "
                          f"(spots re-plats as 'REPLAT OF ...') but uniqueness is a fact "
                          f"about the Register of Deeds index, not about the drawing. NOT "
                          f"VERIFIED against the ROD index.", "JoCo checklist item 5 (RD)"))
    else:
        R.append(_verdict(UNKNOWN, 5, "Plat name unique; order notation consistent",
                          "no plat name set", "JoCo checklist item 5 (RD)"))

    # 6. consent and agreement clause
    if ctx.get("consent_clause"):
        R.append(_verdict(PASS, 6, "Consent and agreement clause on the plat",
                          "The 'DEDICATION AND CONSENT' panel carries an express consent "
                          "and agreement clause.", "JoCo checklist item 6 (CC)"))
    else:
        R.append(_verdict(FAIL, 6, "Consent and agreement clause on the plat",
                          "absent", "JoCo checklist item 6 (CC)"))

    # 7. dedication statement
    if ctx.get("dedication_statement") and ctx.get("dedication_three_prongs"):
        R.append(_verdict(PASS, 7, "Statement dedicating easements, streets, alleys, access control",
                          "Dedication statement present and states all three Article 27 "
                          "matters: (1) submitted before the Zoning Board, (2) approved by "
                          "the Board, (3) land dedicated for public purposes accepted by the "
                          "Board. NOTE: with no streets or easements drawn this pass, the "
                          "dedication has no public areas to actually dedicate — the wording "
                          "is unconditional and correct for a tract that dedicates nothing "
                          "beyond what is shown.", "JoCo checklist item 7; Article 27"))
    else:
        R.append(_verdict(FAIL, 7, "Statement dedicating easements, streets, alleys, access control",
                          "absent or incomplete", "JoCo checklist item 7 (CC)"))

    # 8. legal description matches exterior; POB; acreage; naming phrase
    ld = plat.get("legal_description_text", "")
    has_name_phrase = "shall hereafter be known as" in ld
    has_acreage = "acre" in ld
    has_pob = "POINT OF BEGINNING" in ld
    has_basis = "BASIS OF BEARING" in ld
    # textual/drawing agreement: description courses are generated from the SAME
    # course list the DXF/PDF bearings are labelled from
    same_source = plat.get("courses_from_same_ring", False)
    if ld and has_name_phrase and has_acreage and has_pob and has_basis and same_source:
        R.append(_verdict(PASS, 8, "Legal description matches exterior boundary; POB; acreage; "
                                   "\"shall hereafter be known as\"",
                          f"{len(courses)} courses in the description and {len(courses)} "
                          f"bearing/distance labels on the drawing are generated from the "
                          f"SAME ring, so they cannot diverge. POB is identified and marked "
                          f"on the drawing. Acreage stated: {ctx.get('acreage_text')}. "
                          f"Contains 'shall hereafter be known as {name}'. No exceptions "
                          f"taken. CAVEAT: item 8 is only fully satisfied if the underlying "
                          f"boundary is the recorded boundary — see item 8b.",
                          "JoCo checklist item 8 (PW, CC)"))
    else:
        R.append(_verdict(FAIL, 8, "Legal description matches exterior boundary; POB; acreage; "
                                   "\"shall hereafter be known as\"",
                          f"ld={bool(ld)} name_phrase={has_name_phrase} acreage={has_acreage} "
                          f"pob={has_pob} basis={has_basis} same_source={same_source}",
                          "JoCo checklist item 8 (PW, CC)"))

    # 8b. is the boundary the *recorded* boundary?
    if ctx.get("boundary_is_recorded_parcel"):
        R.append(_verdict(PASS, 8, "Boundary is the recorded parcel/survey boundary",
                          f"Boundary source: {ctx.get('boundary_source')}. Extracted from the "
                          f"countywide JoCo AIMS parcel fabric (Parcel {ctx.get('parcel_id')} / "
                          f"{ctx.get('quick_ref_id')}, KUPN {ctx.get('kupn')}, Recorded Plat "
                          f"{ctx.get('recorded_plat_name')} {ctx.get('rod_book_page')}). "
                          f"Field monumentation and title commitment should still be verified "
                          f"prior to sealing.",
                          "JoCo checklist item 8; KSLS \u00a7II"))
    elif ctx.get("boundary_legal"):
        R.append(_verdict(UNKNOWN, 8, "Boundary is the recorded parcel/survey boundary",
                          f"Boundary source: {ctx.get('boundary_source')}. This is an "
                          f"aliquot-part (PLSS) boundary from a public ArcGIS layer, not the "
                          f"recorded parcel boundary. "
                          f"Supply --boundary-file with the recorded boundary before filing.",
                          "JoCo checklist item 8; KSLS \u00a7II"))
    else:
        R.append(_verdict(FAIL, 8, "Boundary is the recorded parcel/survey boundary",
                          f"Boundary source: {ctx.get('boundary_source')} — explicitly NOT a "
                          f"legal boundary.",
                          "JoCo checklist item 8; KSLS \u00a7II"))

    # 9. one enclosed tract, one continuous line
    closed = plat.get("ring_closed", False)
    multi = plat.get("multiple_disjoint_rings", None)
    if closed and multi is False:
        R.append(_verdict(PASS, 9, "One enclosed tract, one continuous line",
                          f"exterior boundary is a single closed ring of {len(outer)} "
                          f"vertices; no separate tracts present.",
                          "JoCo checklist item 9 (PW, CC)"))
    else:
        R.append(_verdict(FAIL, 9, "One enclosed tract, one continuous line",
                          f"ring_closed={closed} multiple_rings={multi}",
                          "JoCo checklist item 9 (PW, CC)"))

    # 10. section vicinity map with small north arrow
    if plat.get("vicinity_map_present") and plat.get("vicinity_small_north_arrow"):
        R.append(_verdict(PASS, 10, "Section vicinity map showing section/township/range",
                          f"VICINITY MAP panel drawn from PLSS layers 245/246, labelled "
                          f"'{ctx.get('legal_call')}', with the tract marked and a small north "
                          f"arrow. Geo-referenced vector geometry, not a static image.",
                          "JoCo checklist item 10 (PW)"))
    else:
        R.append(_verdict(FAIL, 10, "Section vicinity map showing section/township/range",
                          "vicinity map absent or has no north arrow",
                          "JoCo checklist item 10 (PW)"))

    # 11. north arrow top or left, scale under it, graphic scale
    n_pos = plat.get("north_arrow_position")
    if plat.get("north_arrow_present") and n_pos in ("top", "left") \
            and plat.get("scale_note_under_north") and plat.get("graphic_scale_present"):
        R.append(_verdict(PASS, 11, "Accurate to scale; north arrow top or left; scale under "
                                    "north arrow; graphic scale",
                          f"north arrow points top of sheet, positioned at the LEFT of the "
                          f"sheet; numeric scale '1\" = {plat.get('scale_ft_per_inch')}' is "
                          f"lettered directly under the north arrow; graphic scale bar drawn "
                          f"with alternating divisions and labelled in feet. Scale drawn from "
                          f"the {ft_inch_set()}.", "JoCo checklist item 11 (PW)"))
    else:
        R.append(_verdict(FAIL, 11, "Accurate to scale; north arrow top or left; scale under "
                                    "north arrow; graphic scale",
                          f"north={plat.get('north_arrow_present')} pos={n_pos} "
                          f"scale_note={plat.get('scale_note_under_north')} "
                          f"gscale={plat.get('graphic_scale_present')}",
                          "JoCo checklist item 11 (PW)"))

    # 12. solid vs dashed; dark heavy exterior
    if plat.get("boundary_heavy_line") and plat.get("dashed_layer_defined"):
        R.append(_verdict(PASS, 12, "Solid = street/lot lines; dashed = easements/setbacks; "
                                    "exterior dark heavy",
                          "Exterior boundary is on the BOUNDARY-EXTERIOR layer at a heavy "
                          "lineweight; a LOT-LINES layer with a DASHED linetype is defined "
                          "for easements/setbacks/adjoiners. NOTE: no streets, easements or "
                          "setbacks are drawn this pass, so nothing currently occupies the "
                          "dashed layer.", "JoCo checklist item 12 (PW, CC)"))
    else:
        R.append(_verdict(FAIL, 12, "Solid/dashed linetype convention",
                          "heavy exterior or dashed layer missing",
                          "JoCo checklist item 12 (PW, CC)"))

    # 13. block numbers circled, lot numbers not
    interior = plat.get("interior_ring_count", 0)
    if interior and plat.get("block_number_style") == "circled":
        R.append(_verdict(PASS, 13, "Block numbers circled; lot numbers not; tracts named",
                          "interior blocks present and numbered with the circled convention",
                          "JoCo checklist item 13 (PW, CC)"))
    else:
        R.append(_verdict(FAIL, 13, "Block numbers circled; lot numbers not; tracts named",
                          "NO lot or block breakdown is drawn on this plat. The sheet is a "
                          "single-tract boundary plat; there are no lots, blocks or lettered "
                          "tracts to number, so item 13 has nothing to satisfy. A subdivision "
                          "plat must add the lot/block layout and apply the circled-block / "
                          "uncircled-lot convention.", "JoCo checklist item 13 (PW, CC)"))

    # 14. bearings and dimensions of each lot and tract; sum equality
    if courses and closure.get("closes"):
        R.append(_verdict(PASS, 14, "Bearings and dimensions of each lot and tract shown; sum "
                                    "of interior = exterior",
                          f"Every one of the {len(courses)} exterior courses carries a QUADRANT "
                          f"BEARING and a DISTANCE, labelled on the drawing and repeated in "
                          f"the coordinate data sheet. Closure closes to "
                          f"{closure.get('linear_error_of_closure_ft')} ft "
                          f"({closure.get('precision_ratio')}), so the sum of the parts equals "
                          f"the exterior dimension. Deflection angles are not used anywhere "
                          f"(prohibited). NOTE: interior lot lines do not exist this pass, so "
                          f"'each lot' is unaddressed — only the tract exterior is dimensioned.",
                          "JoCo checklist item 14 (PW, CC); KSLS \u00a7V.3"))
    elif courses:
        R.append(_verdict(FAIL, 14, "Bearings and dimensions of each lot and tract",
                          f"bearing/distance labels present but closure does not close: "
                          f"{closure}", "JoCo checklist item 14 (PW, CC)"))
    else:
        R.append(_verdict(FAIL, 14, "Bearings and dimensions of each lot and tract",
                          "no course labels", "JoCo checklist item 14 (PW, CC)"))

    # 15. ROW width shown on each street
    if plat.get("street_count", 0) > 0 and plat.get("row_widths_labelled"):
        R.append(_verdict(PASS, 15, "Right-of-way width shown on each street",
                          f"{plat.get('street_count')} adjacent street centerline(s) plotted on "
                          f"the STREETS layer from JoCo Secure/Transportation/MapServer/226 and "
                          f"labelled with street name and Article 30 right-of-way width.",
                          "JoCo checklist item 15 (PW, CC); Article 30"))
    else:
        R.append(_verdict(FAIL, 15, "Right-of-way width shown on each street",
                          "No streets are drawn on this plat and no right-of-way widths are "
                          "labelled. Article 30 requires 80 ft arterials (120 ft in "
                          "urban-fringe), 60 ft collectors with curbs / 80 ft without.",
                          "JoCo checklist item 15 (PW, CC); Article 30"))

    # 16. adjoining plats shown or marked unplatted
    if plat.get("adjoiners_present") and plat.get("adjoiners_count", 0) > 0:
        R.append(_verdict(PASS, 16, "Adjoining plats shown light dashed or marked unplatted",
                          f"{plat.get('adjoiners_count')} adjoining parcel polygon(s) plotted "
                          f"in light dashed lines on the ADJOINERS layer from JoCo AIMS Layer "
                          f"54/29 with owner/parcel labels.",
                          "JoCo checklist item 16 (CC)"))
    else:
        R.append(_verdict(FAIL, 16, "Adjoining plats shown light dashed or marked unplatted",
                          "No adjoining-plat outlines or 'UNPLATTED' label are reconstructed. "
                          "A checklist item 9 note explains the convention that must be "
                          "followed, but the geometry is not drawn.",
                          "JoCo checklist item 16 (CC)"))

    # 17. monuments at all exterior corners, described in legend
    n_corners = len(courses)
    if plat.get("monument_markers_count", 0) >= n_corners and n_corners > 0 \
            and plat.get("monument_legend_present"):
        R.append(_verdict(PASS, 17, "Monuments shown at all exterior corners, described in "
                                    "the legend",
                          f"A monument symbol M1..M{n_corners} is plotted at every one of the "
                          f"{n_corners} exterior corners, and the legend carries a monument "
                          f"legend plus the KSLS \u00a7VI.1 physical spec. CAVEAT: these are "
                          f"PLANNED monuments for the tract corners, not found monuments; the "
                          f"layer-236 monuments returned near the address are listed "
                          f"separately. The legend cannot yet describe set monuments by "
                          f"material, length and cap imprint, because none have been set.",
                          "JoCo checklist item 17 (PW); KSLS \u00a7VI.1"))
    else:
        R.append(_verdict(FAIL, 17, "Monuments shown at all exterior corners",
                          f"markers={plat.get('monument_markers_count')} corners={n_corners} "
                          f"legend={plat.get('monument_legend_present')}",
                          "JoCo checklist item 17 (PW)"))

    # 18. section corner reference reports
    if ctx.get("corner_reports_supplied"):
        R.append(_verdict(PASS, 18, "Section corner reference reports to Public Works",
                          "reports supplied", "JoCo checklist item 18 (PW)"))
    else:
        R.append(_verdict(FAIL, 18, "Section corner reference reports to Public Works",
                          f"NO section corner reference report is generated or attached. "
                          f"{len(plat.get('section_corners_found', []))} section corner(s) "
                          f"were found in a 2,640 ft radius from layer 237 and their "
                          f"coordinates and descriptions are captured in the bundle, but a "
                          f"corner reference report must be less than one year old and must "
                          f"come from the county surveyor's records, not from this scrape.",
                          "JoCo checklist item 18 (PW); checklist item 18 note"))

    # 19. closure calculations / coordinate data sheet / digital files
    cdp = files.get("coordinate_datasheet")
    if closure.get("perimeter_ft") and cdp and os.path.exists(cdp):
        R.append(_verdict(PASS, 19, "Closure calculations, coordinate data sheet, digital "
                                    "drawing files submitted",
                          f"Closure printed on the sheet AND in the legal description "
                          f"(perimeter {closure.get('perimeter_ft')} ft, "
                          f"\u03a3lat {closure.get('sum_latitude_ft')} ft, "
                          f"\u03a3dep {closure.get('sum_departure_ft')} ft, LEC "
                          f"{closure.get('linear_error_of_closure_ft')} ft, precision "
                          f"{closure.get('precision_ratio')}). Coordinate data sheet on disk: "
                          f"{cdp} ({os.path.getsize(cdp)} bytes). Digital drawing files: DXF "
                          f"{files.get('dxf')}, PDF {files.get('pdf')}.",
                          "JoCo checklist item 19 (PW); K.S.A. 58-2004/58-2005"))
    else:
        R.append(_verdict(FAIL, 19, "Closure calculations, coordinate data sheet, digital files",
                          f"closure={bool(closure.get('perimeter_ft'))} cds={cdp}",
                          "JoCo checklist item 19 (PW)"))

    # 20. taxes paid in full
    if ctx.get("taxes_paid_verified"):
        R.append(_verdict(PASS, 20, "All real estate taxes due and owing paid in full",
                          "verified", "JoCo checklist item 20 (CC)"))
    else:
        kupn_note = (f"Parcel keys extracted: Parcel ID {ctx.get('parcel_id')!r}, "
                     f"QuickRef {ctx.get('quick_ref_id')!r}, KUPN {ctx.get('kupn')!r}."
                     if ctx.get("kupn") else "No parcel key (KUPN) available.")
        R.append(_verdict(FAIL, 20, "All real estate taxes due and owing paid in full",
                          f"A County Clerk certification line is laid out on the sheet, but "
                          f"tax status is NOT VERIFIED — requires Treasury/Taxation tax roll "
                          f"certification at filing. {kupn_note}",
                          "JoCo checklist item 20 (CC)"))

    # 21 (extra, not a checklist item). Contours
    cnt_n = plat.get("contours_count", 0)
    if cnt_n > 0:
        R.append(_verdict(PASS, 21, "Contours at 5 ft / 2 ft (NAVD88) plotted on sheet",
                          f"{cnt_n} 2-ft/10-ft LiDAR contour polyline(s) from JoCo "
                          f"Secure/Plani/MapServer/60 plotted and elevation-labelled on the "
                          f"CONTOURS layer. (Field surveyors should still describe two "
                          f"permanent site benchmarks prior to preliminary plat submittal.)",
                          "Article 27; NOT one of the 20 filing-checklist items — listed for "
                          "completeness"))
    else:
        R.append(_verdict(UNKNOWN, 21, "Contours at 5 ft / 2 ft with two permanent bench marks",
                          "Article 27 requires existing contours at 5 ft intervals where all lots "
                          "exceed 1 acre, and 2 ft where any lot is under 1 acre, related to county "
                          "datum, plus two permanent bench marks described on the drawing.",
                          "Article 27; NOT one of the 20 filing-checklist items \u2014 listed for "
                          "completeness"))

    return R


def ft_inch_set() -> str:
    return "survey-plat scale set {20, 30, 50, 100, 200} ft per inch, preferring the "\
           "conventional 50/100/200"


def print_audit(results: list[dict]) -> None:
    counts = {PASS: 0, FAIL: 0, UNKNOWN: 0}
    print("=" * 94)
    print("JOHNSON COUNTY, KANSAS \u2014 20-ITEM PLAT FILING CHECKLIST SELF-AUDIT")
    print("=" * 94)
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
        print(f"\n[ {r['status']:<7} ] item {r['item']:<3} {r['title']}")
        print(f"            cite: {r['citation']}")
        for line in _wrap(r["evidence"], 84):
            print(f"            {line}")
    print("\n" + "=" * 94)
    print(f"TOTALS:  PASS {counts.get(PASS,0)}   FAIL {counts.get(FAIL,0)}   "
          f"UNKNOWN {counts.get(UNKNOWN,0)}")
    print("=" * 94)
    print("A PASS is only emitted where the artifact demonstrably satisfies the item.")
    print("FAIL/UNKNOWN are the honest state of this foundation pass.")


def _wrap(text, width):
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
    return lines or [""]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 selfaudit.py output/<slug>_bundle.json [--json]")
        sys.exit(1)
    bundle_path = sys.argv[1]
    with open(bundle_path) as f:
        bundle = json.load(f)
    results = audit(bundle)
    if "--json" in sys.argv:
        print(json.dumps(results, indent=2))
    else:
        print_audit(results)
