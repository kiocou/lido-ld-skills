import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_fixed_stop_sample import audit
from fixed_stop_template import edit_uniform_hold, write_fixed_stop_template


def template(seconds=1):
    points = [{"id": i, "lat": i / 10, "lon": 0, "label": str(i), "require": {
        "turn": "cooperation" if not i else "loiterCooperation",
        "delay": float(seconds) if i else 0.0,
    }} for i in range(4)]
    coordinates = [{"id": p["id"], "geographic": {"latitude": p["lat"], "longitude": p["lon"]}}
                   for p in points[1:]]
    records = [{"mavCmd": 16, "x": 0, "y": 0}]
    for ref in (1, 2, 3, 1):
        records.extend([{"mavCmd": 16, "x": ref * 1_000_000, "y": 0},
                        {"mavCmd": 93, "param1": float(seconds)}])
    records.extend([{"mavCmd": 0}] * (26 - len(records)))
    return {"missionItems": copy.deepcopy(records), "routeDesign": {
        "closed": True, "loop": [0, 1, 1, "all"], "points": points,
        "geometry": {"coordinates": coordinates}, "missionSequence": copy.deepcopy(records),
    }}


class FixedStopTemplate(unittest.TestCase):
    def test_only_observed_values_reproduce_reference_and_preserve_input(self):
        original = template()
        for seconds in range(1, 6):
            with self.subTest(seconds=seconds):
                output = edit_uniform_hold(original, seconds)
                self.assertEqual(template(seconds), output)
                self.assertTrue(audit(output)["closed_returns_to_first"])
                self.assertFalse(audit(output)["ground_station_import_tested"])
        self.assertEqual(original, template())

    def test_no_dropped_closing_hold(self):
        original = template()
        for rows in (original["missionItems"], original["routeDesign"]["missionSequence"]):
            rows[8]["mavCmd"] = 0
        with self.assertRaisesRegex(ValueError, "回到①"):
            edit_uniform_hold(original, 5)

    def test_unsupported_values_and_settings_fail(self):
        for requested in (-1, 0, 6, 2.5, True):
            with self.subTest(requested=requested), self.assertRaises(ValueError):
                edit_uniform_hold(template(), requested)
        varied = template()
        varied["routeDesign"]["points"][1]["require"]["delay"] = 2
        with self.assertRaises(ValueError):
            edit_uniform_hold(varied, 3)
        looped = template()
        looped["routeDesign"]["loop"][0] = 1
        with self.assertRaises(ValueError):
            edit_uniform_hold(looped, 3)

    def test_publish_exclusively_after_round_trip(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            original, output = folder / "input.json", folder / "candidate.ld"
            original.write_text(json.dumps(template()), encoding="utf-8")

            def read(path):
                return json.loads(Path(path).read_text(encoding="utf-8"))

            def fake_writer(data, path):
                Path(path).write_text(json.dumps(data), encoding="utf-8")

            def changed_writer(data, path):
                wrong = copy.deepcopy(data)
                wrong["routeDesign"]["points"][2]["label"] = "changed during write"
                fake_writer(wrong, path)

            with self.assertRaisesRegex(ValueError, "读回"):
                write_fixed_stop_template(original, output, 5, read, changed_writer)
            self.assertEqual({p.name for p in folder.iterdir()}, {original.name})
            result = write_fixed_stop_template(original, output, 5, read, fake_writer)
            self.assertEqual(result["design_hold_seconds"], 5)
            previous = output.read_bytes()
            with self.assertRaises(OSError):
                write_fixed_stop_template(original, output, 3, read, fake_writer)
            self.assertEqual(output.read_bytes(), previous)
            self.assertEqual(read(original), template())
