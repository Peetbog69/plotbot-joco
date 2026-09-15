# Kansas Survey Standards — KSLS Minimum Standards, K.A.R., Coordinates, PLSS

## Where the rules live

- **K.A.R. 66-12-1** does not contain substantive standards — it **adopts by reference** the Kansas
  Society of Land Surveyors' *Minimum Standards for Boundary Surveys and Minimum Standards for
  Mortgagee Title Inspections Standards of Practice*.
  > "The board hereby adopts by reference 'the minimum standards for boundary surveys and minimum
  > standards for mortgagee title inspections standards of practice' adopted by the Kansas society of
  > land surveyors on November 21, 2020."
  The codified regulation references the **Nov 21, 2020** edition; KSLS has since adopted a
  **Dec 1, 2025** edition. Target the KSLS text and check which edition is operative.
- **KSBTP** (Kansas Board of Technical Professions) licenses surveyors, adopts the standards by
  regulation, and pre-approves minimum-standards CE (K.A.R. 66-14-1). https://www.ksbtp.ks.gov/for-individuals/professions/surveyors
- **KSLS Minimum Standards (Dec 1, 2025):** https://ksls.com/resources/Documents/2025%20Minimum%20Standards.pdf

Scope: applies to **every boundary survey and mortgagee title inspection in Kansas**; higher standards
may be imposed by contract, statute, rule or ordinance.

## Survey plat required elements (§V)

Thirteen items, including notably:

> "3. North arrow, scale, graphic scale, legend, date field work was completed, and included angles,
> bearings or azimuths. When bearings or azimuths are shown, their basis must be indicated. **The use
> of deflection angles is prohibited on plats and boundary descriptions.**"

- Found monuments identified by size/type and reputation; set monuments described by dimensions
  (including length), material, and cap material/color/imprint.
- Gaps, gores and overlaps must be shown and dimensioned.
- Excluded items noted as "excluded by agreement with client."
- **§V.12:** "The survey plat must be sealed, signed and dated by the Surveyor in Responsible Charge
  in accordance with current regulations K.A.R. 66-6-1."
- **§V.13:** "Reference to a coordinate system, if any, must use the proper name or abbreviation
  including the year and zone."

## Seal and signature — K.A.R. 66-6-1

- Seal: two concentric circles, outer **1 5/8 in**, inner **1 1/16 in** with LICENSED top, KANSAS
  bottom, license number center, licensee name top / profession bottom between the circles. Rubber
  stamp, embossed or digital seal allowed.
- After sealing: "the licensee shall apply the licensee's handwritten or authenticated digital
  signature and the date across the seal." Seal + signature + date certifies the document was created
  by or under the licensee's responsible charge.
- **Survey plats are specifically enumerated** as documents requiring seal/signature/date.

## Monumentation

- **§VI.1:** "Unless specifically excluded by agreement with the client and noted on the survey plat,
  the Surveyor must establish or confirm the existence of permanent monuments, at each and every
  corner on the boundaries of the parcel or tract of land being surveyed." The client **cannot**
  exclude monuments required by statute, regulation or §II.
- **Spec:** metallic bar or pipe detectable by commonly used magnetic locators, with a cap bearing the
  surveyor's registration number (or corporate registration number, e.g. "CLS 000", or the agency
  name). Minimum **1/2 inch** inside diameter (pipe) or **1/2 inch** diameter (solid rod), minimum
  **24 inches** long. Drilled holes and chiseled marks acceptable on concrete, rock, metal.
- Witness/offset monuments when placement at the true corner is impractical: not offset by fractional
  feet or less than 2 ft from the true corner, and lying on a line of the survey or its prolongation.
- USPLSS corners in pavement in high-traffic areas or within state/federal highway ROW may be
  witnessed by an offset bar set within **200 ft** on a section or quarter-section line.
- **K.S.A. 58-2002:** a USPLSS corner or section center used in control must be monumented **before**
  use. **58-2001(a):** all exterior subdivision corners monumented before recording.

## Precision

**§VIII:** "The true horizontal distance between any two points whose positions are stated relative to
 each other, whether directly or indirectly by calculation, must not differ from the reported distance
 by more than **1 part in 10,000 plus 0.10 feet**." Expressly **not** a standard for accepting or
rejecting existing monumentation. No separate GNSS/positional accuracy class exists in Kansas rule.

## Boundary descriptions (§II)

- A metes and bounds description must originate from a **monumented corner or monumented witness corner**.
- In unplatted areas the point of beginning must be a corner of an **aliquot part of a section or a
  government lot**, or a monumented corner along the exterior of an adjoining recorded subdivision.
- Except for tracts inside a recorded subdivision plat, the description must state the **basis of
  bearing**, government lot or aliquot part, section, township, range and county.
- New boundary descriptions (not subdivision plats) also carry the preparer's name, license number
  and date of preparation in the caption or body.

## USPLSS practice

- **BLM Manual of Surveying Instructions, 2009** (Ch. III, V–IX) is the gap-filler when the standards,
  Kansas law, original GLO notes/plats or prior competent surveys give no clear guidance.
- An originally monumented USPLSS corner may be deemed **lost only if there is less than a
  preponderance of evidence** supporting its original location (K.S.A. 19-1412, 19-1422).
- Existent / obliterated / lost corner definitions and the duty to reconcile a significant difference
  with another surveyor drive the notes on the plat.

## Coordinate systems

- **Legacy Kansas State Plane (NAD83), US survey feet: EPSG/WKID 3419 = Kansas North** (FIPS zone
  1501, ADS 3926), **EPSG/WKID 3420 = Kansas South** (FIPS 1502, ADS 3951). Johnson County is in the
  **north** zone. **WKID 3419 is what PlotBot uses.**
- **Kansas Regional Coordinate System (KRCS)** — 20 low-distortion NAD83 zones (Goodland, Colby,
  Oberlin, Hays, Great Bend, Beloit, Salina, Manhattan, Emporia, Atchison, **Kansas City**, Ulysses,
  Garden City, Dodge City, Larned, Pratt, Wichita, Arkansas City, Coffeyville, Pittsburg), developed
  by KDOT circa **2017** (not 2022). Motivation: State Plane distortion in Kansas runs -236 to +35 ppm,
  too much for engineering plans, plats and legal descriptions. No EPSG codes for KRCS zones are
  confirmed — do not invent WKIDs.
- **SPCS2022** (on the modernized NSRS/NATRF2022) adds a **Kansas City "KANC" special-use zone**
  shared with Missouri. Still in rollout; don't assume EPSG codes exist.
- **2024 SB 424 (Ch. 12)** rewrote the Kansas plane coordinate system act:
  - PLSS-referenced descriptions are "the basic and prevailing method" and **prevail over coordinate
    descriptions in any conflict**.
  - A tract crossing adjacent zones **shall** be referred exclusively to one zone, specified.
  - The zone plus geodetic datum and coordinate epoch (decimal years) must be specified.
  - If feet are used, **one foot = 0.3048 m exactly** (changed from the 1200/3937 US survey foot).
  - The act does not prohibit other networks, and names the Kansas regional coordinate system as
    NAD83-based and KDOT-developed.

## PLSS in Kansas

- **Sixth Principal Meridian.** Baseline at ~40°N (Nebraska line). Townships numbered **1–35 South**
  to Oklahoma; ranges **1–25 East** to Missouri, **1–43 West** to Colorado. Standard parallels every
  30 miles.
- Sections number serpentine from the **NE corner**, ending at 36 in the **SE corner**; ~640 acres each.
- Aliquot-part calls are written **smallest to largest**: "SW1/4 SE1/4 SW1/4 sec. 7, T. 9 S., R. 5 E."
  The alternate geohydrology shorthand (a/b/c/d counterclockwise) is **not** for legal descriptions.
- **Irregularities are normal, don't assume square sections:** townships with fewer than 36 sections,
  sections under 640 acres along the E/S/W borders, the 1855 misplacement of the Sixth PM (Range 8
  East sections unusually wide, exceeding 13,000 ft at the Oklahoma line), section lines changing
  direction at quarter corners, meandered water over 25 acres creating partial sections, the Fort
  Riley exclusion and the Republican River Bridge Company special sections. These fractional parcels
  are **government lots**.
- Source: Kansas Geological Survey, Public Information Circular 20, https://kgs.ku.edu/public-land-survey-system-kansas

## Sources

- K.A.R. 66-12-1: https://www.law.cornell.edu/regulations/kansas/K-A-R-66-12-1
- K.A.R. 66-6-1: https://www.law.cornell.edu/regulations/kansas/K-A-R-66-6-1
- KSLS Minimum Standards 2025: https://ksls.com/resources/Documents/2025%20Minimum%20Standards.pdf
- KSBTP surveyors: https://www.ksbtp.ks.gov/for-individuals/professions/surveyors
- KRCS: https://krcs.kansasgis.org/ and DKOT/DASC KRCS projection poster
- 2024 SB 424: https://www.sos.ks.gov/publications/sessionlaws/2024/Chapter-12-SB-424.html
- KGS PIC-20: https://kgs.ku.edu/public-land-survey-system-kansas
