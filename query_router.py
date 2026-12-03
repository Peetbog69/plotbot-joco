#!/usr/bin/env python3
"""query_router.py -- jurisdiction-aware dispatch for PlotBot.

PlotBot now serves two counties with two different GIS backends:

    joco   -> plotbot_query.py  (Johnson County KS, WKID 3419)
    greene -> greene_query.py   (Greene County / Springfield MO, WKID 102698)

The router owns *only* jurisdiction detection and dispatch. It does not
reimplement either engine, does not relax either engine's disclaimers, and
never sends user messaging tokens into a report.

Usage
-----
    python query_router.py '111 S Cherry St, Olathe, KS'
    python query_router.py '3155 S FERGUSON AVE, SPRINGFIELD, 65807'
    python query_router.py '1247 S PLAZA AVE, SPRINGFIELD' --detect-only
    python query_router.py '881802302027' --json /tmp/greene_pin.json
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Optional

import plotbot_query as joco
import greene_query as greene

ROUTER_VERSION = "1.0.0"

JOCO = "joco"
GREENE = "greene"
JURISDICTIONS = (JOCO, GREENE)

# Signal weights. A bare "Springfield" is enough to route to Greene; a bare
# "Olathe" is enough to route to JoCo. Conflicting signals are refused rather
# than guessed at.
_GREENE_SIGNALS = (
    ("springfield", 7),
    ("greene county", 7),
    ("greene co", 6),
    ("missouri", 6),
    ("sw mo", 6),
    (" mo ", 4),
)
_JOCO_SIGNALS = (
    ("johnson county", 7),
    ("overland park", 6),
    ("olathe", 6),
    ("jocogov", 7),
    ("joco", 7),
    ("shawnee", 5),
    ("lenexa", 5),
    ("leawood", 5),
    ("kansas", 5),
    (" ks ", 6),
)

_GREENE_ZIP_PREFIXES = ("658",)
_JOCO_ZIP_PREFIXES = ("660", "661", "662")


@dataclass
class Detection:
    jurisdiction: Optional[str]
    confidence: str
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _normalize(*parts: Optional[str]) -> str:
    text = " ".join(str(p) for p in parts if p)
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return " " + " ".join(tokens) + " "


def looks_like_pin(text: str) -> bool:
    """True for a bare numeric parcel identifier (Greene PIN or JoCo KUPN)."""
    stripped = text.strip()
    return bool(re.fullmatch(r"\d{12}|\d{19}", stripped))


def detect(text: str, city: Optional[str] = None,
           jurisdiction: Optional[str] = None) -> Detection:
    """Decide which county engine owns ``text``.

    Explicit ``jurisdiction`` always wins. Otherwise weighted signals from the
    address (and optional city hint) are scored; ties and zero-signal inputs
    return ``jurisdiction=None`` so callers can ask for clarification.
    """
    if jurisdiction is not None:
        if jurisdiction not in JURISDICTIONS:
            raise ValueError(
                "jurisdiction must be one of %s, got %r" % (JURISDICTIONS, jurisdiction)
            )
        return Detection(jurisdiction, "explicit",
                         ["explicit jurisdiction override"])

    norm = _normalize(text, city)
    reasons: list[str] = []
    scores = {GREENE: 0, JOCO: 0}

    if re.fullmatch(r"\d+", text.strip()):
        length = len(text.strip())
        if length == 12:
            scores[GREENE] += 12
            reasons.append("12-digit numeric PIN -> Greene County assessor")
        elif length == 19:
            scores[JOCO] += 12
            reasons.append("19-digit numeric KUPN -> JoCo IMS")

    for zip_code in re.findall(r"\b(\d{5})(?:-\d{4})?\b", text):
        if zip_code.startswith(_GREENE_ZIP_PREFIXES):
            scores[GREENE] += 9
            reasons.append("ZIP %s -> Springfield MO" % zip_code)
        if zip_code.startswith(_JOCO_ZIP_PREFIXES):
            scores[JOCO] += 9
            reasons.append("ZIP %s -> Johnson County KS" % zip_code)

    for phrase, weight in _GREENE_SIGNALS:
        if phrase in norm:
            scores[GREENE] += weight
            reasons.append("%r -> Greene County" % phrase.strip())

    for phrase, weight in _JOCO_SIGNALS:
        if phrase in norm:
            scores[JOCO] += weight
            reasons.append("%r -> Johnson County" % phrase.strip())

    g, j = scores[GREENE], scores[JOCO]
    if g == 0 and j == 0:
        return Detection(None, "none", reasons + ["no jurisdiction signal found"])
    if g == j:
        return Detection(None, "ambiguous",
                         reasons + ["conflicting signals: greene=%d joco=%d" % (g, j)])

    winner = GREENE if g > j else JOCO
    margin = abs(g - j)
    # Both counties present and no clear winner: refuse to guess. A wrong
    # jurisdiction silently plots the wrong parcel, which is worse than asking.
    if g > 0 and j > 0 and margin < 6:
        return Detection(None, "ambiguous",
                         reasons + ["conflicting signals: greene=%d joco=%d"
                                    % (g, j)])
    confidence = "high" if margin >= 6 else "medium"
    reasons.append("score greene=%d joco=%d (margin %d)" % (g, j, margin))
    return Detection(winner, confidence, reasons)


def split_street_city(text: str, city: Optional[str] = None) -> tuple[str, str]:
    """Split an address into (Street, City) for the Greene locator.

    The Springfield composite locator takes Street + City as separate
    parameters. Passing a whole "..., SPRINGFIELD, 65807" string as Street is
    wasteful and fragile, so the trailing city/ZIP is stripped here.
    """
    if city:
        return text.split(",")[0].strip(), city

    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) < 2:
        return text.strip(), "Springfield"
    street = parts[0]
    for part in parts[1:]:
        match = re.search(r"\b(springfield|greene(?:\s+county)?)\b", part, re.I)
        if match:
            return street, match.group(1).title().replace("County", "County")
    # A ZIP-only tail is still Springfield for the canonical engine's default.
    return street, "Springfield"


def _greene_pin_report(pin: str) -> dict:
    """Direct attribute lookup against the canonical assessor parcel layer."""
    data = greene._query_service(
        greene.SERVICES["parcels_assessor"],
        where="PIN = '%s'" % pin,
        out_fields=greene.PARCEL_FIELDS,
        return_geometry=True,
    )
    if "error" in data:
        return {"error": "Greene PIN query failed: %s" % data["error"]}
    parcels = greene._extract_features(data)
    return {
        "query_type": "greene_pin",
        "pin": pin,
        "parcels_count": len(parcels),
        "parcels": parcels,
    }


def route(text: str, city: Optional[str] = None,
          jurisdiction: Optional[str] = None,
          quiet: bool = True) -> dict:
    """Detect jurisdiction and run the matching engine.

    Always returns a dict. Structured errors carry ``error`` and
    ``detection`` keys instead of raising, so callers can report cleanly.
    """
    detection = detect(text, city, jurisdiction)
    if detection.jurisdiction is None:
        return {
            "error": "AMBIGUOUS_JURISDICTION: cannot route input; "
                     "pass --jurisdiction joco|greene. Signals: %s"
                     % "; ".join(detection.reasons),
            "detection": detection.as_dict(),
            "_jurisdiction": None,
        }

    sink = io.StringIO() if quiet else sys.stdout
    try:
        if looks_like_pin(text):
            if detection.jurisdiction == GREENE:
                with contextlib.redirect_stdout(sink):
                    report = _greene_pin_report(text.strip())
            else:
                return {
                    "error": "JOCO_PIN_LOOKUP_UNSUPPORTED: JoCo KUPN lookup "
                             "requires an AIMS geometry query; pass a full "
                             "Olathe/Overland Park address instead. KUPN=%s"
                             % text.strip(),
                    "detection": detection.as_dict(),
                    "_jurisdiction": JOCO,
                }
        elif detection.jurisdiction == GREENE:
            street, resolved_city = split_street_city(text, city)
            with contextlib.redirect_stdout(sink):
                report = greene.generate_report(street, resolved_city)
        else:
            with contextlib.redirect_stdout(sink):
                report = joco.generate_report(text)
    except Exception as exc:  # noqa: BLE001 - engines fail in many ways
        return {
            "error": "ENGINE_FAILURE: %s: %s" % (type(exc).__name__, exc),
            "detection": detection.as_dict(),
            "_jurisdiction": detection.jurisdiction,
        }

    report["_jurisdiction"] = detection.jurisdiction
    report["_engine"] = ("greene_query.py" if detection.jurisdiction == GREENE
                         else "plotbot_query.py")
    report["_router_version"] = ROUTER_VERSION
    report["_detection"] = detection.as_dict()
    return report


def format_report(report: dict) -> str:
    """Format a routed report with its owning engine's formatter."""
    if report.get("error"):
        return "ERROR: %s" % report["error"]
    jurisdiction = report.get("_jurisdiction")
    if jurisdiction == GREENE:
        if report.get("query_type") == "greene_pin":
            lines = ["Greene County parcel PIN %s: %d match(es)"
                     % (report.get("pin"), report.get("parcels_count", 0))]
            for parcel in report.get("parcels", []):
                lines.append("  PIN %s | %s | ADR %s %s | %s" % (
                    parcel.get("PIN", "?"), parcel.get("OWN1", "?"),
                    parcel.get("ADRNO", ""), parcel.get("ADRSTR", ""),
                    parcel.get("_geom_type", "no geometry")))
            return "\n".join(lines)
        return greene.format_report_text(report)
    if jurisdiction == JOCO:
        return joco.format_report_text(report)
    return "ERROR: report has no jurisdiction stamp"


def main() -> int:
    parser = argparse.ArgumentParser(description="PlotBot jurisdiction router")
    parser.add_argument("address", help="address, city, or parcel identifier")
    parser.add_argument("--city", help="city hint for the Greene locator")
    parser.add_argument("--jurisdiction", choices=JURISDICTIONS,
                        help="force an engine (skips detection)")
    parser.add_argument("--detect-only", action="store_true",
                        help="print detection and exit without querying")
    parser.add_argument("--json", metavar="PATH",
                        help="also write the full report to PATH")
    parser.add_argument("--quiet", action="store_true",
                        help="suppress engine progress chatter")
    args = parser.parse_args()

    if args.detect_only:
        print(json.dumps(detect(args.address, args.city,
                                args.jurisdiction).as_dict(), indent=2))
        return 0

    report = route(args.address, city=args.city,
                   jurisdiction=args.jurisdiction, quiet=not args.quiet)
    print(format_report(report))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(report, fh, indent=2, default=str)
        print("\nJSON saved: %s" % args.json, file=sys.stderr)
    return 1 if report.get("error") else 0


if __name__ == "__main__":
    sys.exit(main())
