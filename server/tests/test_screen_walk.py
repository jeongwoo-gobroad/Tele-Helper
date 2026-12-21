import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from checks.screen_walk import Case, public_cases, score
from tele.vision import guidance_mark


class ScreenWalkTests(unittest.TestCase):
    def test_scoring_respects_cropped_origin_and_letterbox(self):
        case = Case("ex01", "apps", "", (190, 390, 210, 410), None, (100, 200, 500, 1000))
        bounds = (40, 80, 400, 800)
        grid = (4, 8)

        def evaluate(cell, vertex=""):
            data = dict(mode="point" if vertex else "cell", vertex=vertex,
                        cell=cell, color="blue", opacity=45)
            return score(case, grid, cell, guidance_mark(data, grid, bounds), bounds)

        for cell, corner in [("B3", "tl"), ("A2", "br"), ("A3", "tr"), ("B2", "bl")]:
            self.assertTrue(evaluate(cell, corner)["center_hit"])
        self.assertTrue(evaluate("B3")["hit"])
        self.assertFalse(evaluate("B3", "br")["hit"])
        self.assertFalse(evaluate("A2")["hit"])
        self.assertFalse(evaluate("")["hit"])
        absent = Case("ex02", "missing", "", None, None, case.crop)
        self.assertTrue(score(absent, grid, "", None, bounds)["hit"])
        self.assertFalse(score(absent, grid, "B3", None, bounds)["hit"])

    def test_manifest_rejects_old_changed_and_repeated_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "tasks.json"
            image = base / "roi.png"
            cv2.imwrite(str(image), np.zeros((40, 20, 3), dtype=np.uint8))
            item = dict(id="app01", file=image.name, date="2026-06-02", url="https://example.org/",
                        group="apps", sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                        crop=[0, 0, 20, 40], target=[5, 5, 8, 8], question="test")
            path.write_text(json.dumps([item]), encoding="utf-8")
            self.assertEqual(next(public_cases(path)).name, "app01")
            for entries in ([dict(item, date="2026-06-01")], [dict(item, sha256="wrong")],
                            [item, dict(item, id="app02")], [dict(item, file="../roi.png")],
                            [dict(item, target=[5, 5, 8, 42])]):
                path.write_text(json.dumps(entries), encoding="utf-8")
                with self.assertRaises(ValueError):
                    list(public_cases(path))
