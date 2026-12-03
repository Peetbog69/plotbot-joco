#!/usr/bin/env python3
"""Sprint 9 regressions for PlotBot's mobile tract zoom + 2.1x font scaling.

Offline and deterministic. Run with the repo venv (it has matplotlib/PIL):

    .venv/bin/python test_mobile_output.py
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

import pipeline
import platgen


HERE = Path(__file__).resolve().parent


class MobileTextScaling(unittest.TestCase):
    def test_2_1x_lane_is_exact(self):
        for layer in (platgen.L_BEARING, platgen.L_MONUMENT, platgen.L_POB):
            with self.subTest(layer=layer):
                self.assertAlmostEqual(
                    platgen.mobile_text_scale(layer, 4.0), 8.4, places=9
                )
                self.assertAlmostEqual(
                    platgen.mobile_text_scale(layer, 5.0),
                    5.0 * platgen.MOBILE_TEXT_SCALE,
                    places=9,
                )

    def test_other_lanes(self):
        cases = (
            (platgen.L_BUILDING, 4.0, 7.0),
            (platgen.L_STREET, 4.0, 7.0),
            (platgen.L_ADJOINER, 4.0, 7.0),
            (platgen.L_NOTES, 5.2, 5.2 * 1.65),
            (platgen.L_NOTES, 5.3, 5.3 * 1.50),
            (platgen.L_TITLE, 7.0, 7.0 * 1.50),
            (platgen.L_TITLE, 8.0, 8.0 * 1.35),
        )
        for layer, raw, expected in cases:
            with self.subTest(layer=layer, raw=raw):
                self.assertAlmostEqual(
                    platgen.mobile_text_scale(layer, raw), expected, places=9
                )

    def test_scaling_is_applied_once_not_compounded(self):
        source = (HERE / "platgen.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("sz = mobile_text_scale(layer, raw_sz)"), 1)
        self.assertNotIn("sz *= ", source)
        self.assertNotIn("sz = sz *", source)
        # render_pdf has exactly one call site; the zoom is a crop of that render.
        self.assertEqual(source.count("render_pdf(ops, pdf_path)"), 1)


class TractCropBox(unittest.TestCase):
    def test_nominal_box(self):
        self.assertEqual(
            platgen.tract_crop_box(1000, 800), (190, 216, 660, 528)
        )

    def test_degenerate_images_raise_clearly(self):
        for width, height in ((0, 0), (15, 100), (100, 15), (-4, 100)):
            with self.subTest(width=width, height=height):
                with self.assertRaises(ValueError):
                    platgen.tract_crop_box(width, height)

    def test_small_images_still_produce_positive_area_in_bounds(self):
        for width, height in ((16, 16), (17, 17), (20, 20), (100, 100), (401, 711)):
            with self.subTest(width=width, height=height):
                left, top, right, bottom = platgen.tract_crop_box(width, height)
                self.assertTrue(0 <= left < right <= width)
                self.assertTrue(0 <= top < bottom <= height)

    def test_real_pil_crop_roundtrip(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "sheet.png")
            out = os.path.join(tmp, "tract_zoom.png")
            Image.new("RGB", (400, 600), "white").save(src)
            with Image.open(src) as im:
                box = platgen.tract_crop_box(*im.size)
                im.crop(box).save(out)
            with Image.open(out) as zoom:
                self.assertEqual(
                    zoom.size, (box[2] - box[0], box[3] - box[1])
                )


class PipelineGuardrails(unittest.TestCase):
    def test_zoom_viewport_guard(self):
        self.assertTrue(pipeline.zoom_limits_ok((30, 310), (120, 600)))
        self.assertFalse(pipeline.zoom_limits_ok((310, 30), (120, 600)))
        self.assertFalse(pipeline.zoom_limits_ok((30, 30), (120, 600)))
        self.assertFalse(pipeline.zoom_limits_ok((30, 310), (600, 120)))

    def test_survey_disclaimer_not_weakened(self):
        ctx = platgen.PlatContext("TEST ADDRESS", "TEST TRACT", "Johnson", "Unincorporated")
        self.assertEqual(ctx.license_no, "(not sealed \u2014 draft)")
        source = (HERE / "platgen.py").read_text(encoding="utf-8")
        self.assertIn("(draft \\u2014 not sealed)", source)
        self.assertIn("SURVEYOR'S SEAL", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
