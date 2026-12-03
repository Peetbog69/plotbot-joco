#!/usr/bin/env python3
"""test_end_to_end.py -- Sprint 7 verification for dual-county PlotBot.

Default run is offline and deterministic: jurisdiction detection, canonical
file integrity, and address splitting. Pass --live to add real ArcGIS
end-to-end queries against both counties.

    python test_end_to_end.py
    python test_end_to_end.py --live --output output/sprint7-results.json
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import unittest
from datetime import datetime, timezone

import query_router as router

LIVE = "--live" in sys.argv
sys.argv = [a for a in sys.argv if a != "--live"]

OUTPUT = None
if "--output" in sys.argv:
    idx = sys.argv.index("--output")
    OUTPUT = sys.argv[idx + 1]
    del sys.argv[idx:idx + 2]

SOURCE_DIR = "/root/research/aurora-plotbot-20260914/raw/plotbot-ship-dir"
HERE = os.path.dirname(os.path.abspath(__file__))
CANONICAL = {
    "greene_query.py": 22979,
    "greene_dxf.py": 37612,
    "greene_render.py": 7275,
}

EVIDENCE: list[dict] = []

# Unparsed model tool-call markers must never reach a user-facing channel.
TOOL_TOKEN_RE = re.compile(
    r"<\uff5c\uff5cDSML\uff5c\uff5c|<\|\|DSML\|\||<\|(?:im_start|im_end|assistant|tool_call)\|>"
)


class OfflineTests(unittest.TestCase):
    def test_canonical_files_byte_identical(self):
        for name, expected_size in CANONICAL.items():
            src = os.path.join(SOURCE_DIR, name)
            dst = os.path.join(HERE, name)
            self.assertTrue(os.path.isfile(src), "missing canonical source: " + src)
            self.assertTrue(os.path.isfile(dst), "missing deployed file: " + dst)
            with open(src, "rb") as fh:
                original = fh.read()
            with open(dst, "rb") as fh:
                deployed = fh.read()
            self.assertEqual(len(deployed), expected_size, name + " size drift")
            self.assertEqual(hashlib.sha256(deployed).digest(),
                             hashlib.sha256(original).digest(),
                             name + " differs from canonical")

    def test_greene_addresses_detected(self):
        for address in ("3155 S FERGUSON AVE, SPRINGFIELD, 65807",
                        "1247 S PLAZA AVE, SPRINGFIELD",
                        "1420 E Commercial St, Springfield, MO"):
            with self.subTest(address=address):
                d = router.detect(address)
                self.assertEqual(d.jurisdiction, router.GREENE)
                self.assertIn(d.confidence, ("high", "medium"))

    def test_joco_addresses_detected(self):
        for address in ("111 S Cherry St, Olathe, KS",
                        "12345 Overland Park Dr, Overland Park, 66210"):
            with self.subTest(address=address):
                d = router.detect(address)
                self.assertEqual(d.jurisdiction, router.JOCO)

    def test_pin_widths_detected(self):
        self.assertEqual(router.detect("881802302027").jurisdiction, router.GREENE)
        self.assertEqual(router.detect("0460973501013001000").jurisdiction, router.JOCO)

    def test_ambiguous_and_unknown_refused(self):
        for address in ("123 Main St", "Springfield, KS and Olathe, MO"):
            with self.subTest(address=address):
                self.assertIsNone(router.detect(address).jurisdiction)
                report = router.route(address)
                self.assertIn("error", report)
                self.assertIsNone(report["_jurisdiction"])

    def test_explicit_override_wins(self):
        d = router.detect("3155 S FERGUSON AVE", jurisdiction="greene")
        self.assertEqual(d.jurisdiction, router.GREENE)
        self.assertEqual(d.confidence, "explicit")
        with self.assertRaises(ValueError):
            router.detect("x", jurisdiction="somewhere-else")

    def test_city_hint_and_split(self):
        d = router.detect("3155 S FERGUSON AVE", city="Springfield")
        self.assertEqual(d.jurisdiction, router.GREENE)
        street, city = router.split_street_city("3155 S FERGUSON AVE, Springfield, 65807")
        self.assertEqual(street, "3155 S FERGUSON AVE")
        self.assertEqual(city, "Springfield")


@unittest.skipUnless(LIVE, "pass --live for real ArcGIS queries")
class LiveTests(unittest.TestCase):
    def _run(self, name, address, expected_jurisdiction, expected_pin,
             city=None):
        started = time.time()
        report = router.route(address, city=city)
        elapsed = round(time.time() - started, 2)
        evidence = {
            "name": name,
            "address": address,
            "jurisdiction": report.get("_jurisdiction"),
            "error": report.get("error"),
            "seconds": elapsed,
        }
        EVIDENCE.append(evidence)

        self.assertNotIn("error", report, report.get("error"))
        self.assertEqual(report["_jurisdiction"], expected_jurisdiction)
        self.assertEqual(report["_engine"],
                         "greene_query.py" if expected_jurisdiction == router.GREENE
                         else "plotbot_query.py")

        text = router.format_report(report)
        self.assertGreater(len(text), 200, "formatted report too short")
        self.assertIsNone(TOOL_TOKEN_RE.search(text),
                          "unparsed model tool-call token leaked into report")

        if expected_jurisdiction == router.GREENE:
            parcels = (report.get("parcel") or {}).get("parcels") or []
            pins = [str(p.get("PIN")) for p in parcels]
            self.assertTrue(pins, "no Greene parcel polygons returned")
            if expected_pin:
                self.assertIn(expected_pin, pins)
            evidence["pins"] = pins[:5]
        else:
            parcel = report.get("parcel") or {}
            self.assertTrue(parcel.get("found"), "no JoCo parcel found")
            evidence["kupn"] = (parcel.get("attributes") or {}).get("GeoKUPN")
        evidence["report_chars"] = len(text)
        return report

    def test_live_greene_ferguson(self):
        self._run("greene_ferguson",
                  "3155 S FERGUSON AVE, SPRINGFIELD, 65807",
                  router.GREENE, "881802302027")

    def test_live_greene_plaza(self):
        self._run("greene_plaza", "1247 S PLAZA AVE, SPRINGFIELD",
                  router.GREENE, "881228111028")

    def test_live_greene_pin(self):
        report = router.route("881802302027")
        self.assertNotIn("error", report, report.get("error"))
        self.assertEqual(report["query_type"], "greene_pin")
        self.assertEqual(report["_jurisdiction"], router.GREENE)
        self.assertGreaterEqual(report["parcels_count"], 1)
        EVIDENCE.append({
            "name": "greene_pin", "pin": "881802302027",
            "jurisdiction": router.GREENE,
            "parcels_count": report["parcels_count"],
        })

    def test_live_joco_cherry(self):
        self._run("joco_cherry", "111 S Cherry St, Olathe, KS",
                  router.JOCO, None)


if __name__ == "__main__":
    started = time.time()
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    )
    summary = {
        "sprint": "sprint7-greene-port",
        "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "live": LIVE,
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "seconds": round(time.time() - started, 2),
        "ok": result.wasSuccessful(),
        "evidence": EVIDENCE,
    }
    print("\n" + json.dumps(summary, indent=2))
    if OUTPUT:
        os.makedirs(os.path.dirname(os.path.abspath(OUTPUT)), exist_ok=True)
        with open(OUTPUT, "w") as fh:
            json.dump(summary, fh, indent=2)
            fh.write("\n")
        print("results written: " + OUTPUT, file=sys.stderr)
    sys.exit(0 if result.wasSuccessful() else 1)
