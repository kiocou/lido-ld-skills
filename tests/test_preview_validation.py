"""Regression tests; never import or execute the proprietary route codec."""
import ast
import math
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "scripts"))

from PIL import Image
from preview_report import _line_touches_box, _nice_m
from preview_styles import Geo, edge_labels, render
from route_validation import (checked_coordinates, checked_waypoint_index, finite,
                              parse_latlon, split_fields, validate_point_rows, validate_spec)


def pure_source_functions():
    """Check integration of only the explicitly listed pure source definitions."""
    path = HERE / "scripts" / "ld_route.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {"to_latlon", "shape_enu", "shape_enu2", "_rdp", "_limit_pts",
             "parse_bearing", "make_spec", "summary"}
    defs = {x.name: x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name in names}
    env = {"math": math, "_re": re, "checked_coordinates": checked_coordinates,
           "checked_waypoint_index": checked_waypoint_index, "finite": finite,
           "parse_latlon": parse_latlon, "split_fields": split_fields,
           "validate_point_rows": validate_point_rows}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in {"_DIRS", "TURN_ALIAS"}:
                env[name] = ast.literal_eval(node.value)
    code = compile(ast.Module(body=list(defs.values()), type_ignores=[]), str(path), "exec")
    exec(code, env)
    return env


def config(**overrides):
    return dict({"shape":"triangle", "lat":30.0, "lon":110.0, "size":30.0,
                 "n":3, "alt":30.0, "hspeed":4.0, "vspeed":2.0}, **overrides)


class CoordinateTests(unittest.TestCase):
    def test_document_examples_preserve_axes(self):
        a = parse_latlon('115°16\'02"E,28°31\'32"N')
        b = parse_latlon('28°31′32″N，115°16′02″E')
        self.assertAlmostEqual(a[0], 28 + 31/60 + 32/3600)
        self.assertAlmostEqual(a[1], 115 + 16/60 + 2/3600)
        self.assertEqual(a, b)

    def test_west_and_south_keep_sign(self):
        self.assertEqual(parse_latlon("75W, 12S"), (-12, -75))
        self.assertEqual(parse_latlon("南".join(("12", ",75西"))), (-12, -75))
        self.assertEqual(parse_latlon("28.5239,115.27"), (28.5239, 115.27))

    def test_no_silent_swap_of_unmarked_pair(self):
        with self.assertRaisesRegex(ValueError, "超出范围"):
            parse_latlon("115.27,28.5239")

    def test_malformed_pairs_are_rejected(self):
        for value in ('12E,25W', '12N,25S', '91N,111E', '90°1\'N,111E',
                      '12°60\'N,25E', '12°03\'60"N,25E', '-12N,25E',
                      '12,,25', '12,25,30', 'NaN,110', 'inf,110'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_latlon(value)

    def test_non_finite_geometry_rejected(self):
        for pair in [(float("nan"), 30), (25, float("inf")), (True, 0), (0, 181)]:
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                checked_coordinates(*pair)
        self.assertEqual(checked_coordinates(-90,180),(-90,180))

    def test_waypoint_ids_cannot_index_H_or_wrap(self):
        self.assertEqual(checked_waypoint_index("1",3),1)
        self.assertEqual(checked_waypoint_index(3,3),3)
        for value in ["0","-1","1.9","3.0",4,"",True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                checked_waypoint_index(value,3)

    def test_partial_h_does_not_move_to_a_default(self):
        build = pure_source_functions()["make_spec"]
        for kw in [{"h_lat":25}, {"h_lon":110}, {"h_lat":25,"h_lon":float("nan")},
                   {"h_lat":25,"h_lon":110,"h_dms":"26N,110E"}]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                build(config(**kw))

    def test_edit_indices_also_validate_reference_edges(self):
        build = pure_source_functions()["make_spec"]
        spec = build(config(h_dms="110E, 30N"))
        self.assertEqual((spec["takeoff"]["lat"],spec["takeoff"]["lon"]),(30,110))
        self.assertNotEqual(spec["takeoff"]["lat"],spec["waypoints"][0]["lat"])
        for kw in [{"h_rel":"0,N,10"}, {"h_rel":"4,N,10"}, {"heading":45,"heading_edge":"1-1"},
                   {"heading":45,"heading_edge":"0-1"}]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                build(config(**kw))

    def test_verify_summary_does_not_claim_vendor_import(self):
        summary = pure_source_functions()["summary"]
        ps = [{"lat":30,"lon":110},{"lat":30.0004,"lon":110}]
        data = dict(routeDesign={"points":ps,"closed":False}, missionItems=[])
        self.assertEqual(summary(data)["waypoints"], 1)
        self.assertIs(summary(data)["ground_station_import_tested"],False)
        for points in ([], [{"lat":113,"lon":34}], [{"lat":30,"lon":110,"height":float("nan")}]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                summary(dict(routeDesign={"points":points}, missionItems=[]))

    def test_spec_requires_independent_h_and_bool_closed(self):
        base = dict(takeoff={"lat":30,"lon":110}, waypoints=[{"lat":30,"lon":110}], closed=False)
        validate_spec(base)  # H and a waypoint may share coordinates without sharing an index.
        for val in ("false", 0, None):
            with self.subTest(val=val), self.assertRaises(ValueError):
                validate_spec(dict(base, closed=val))
        with self.assertRaises(ValueError):
            validate_spec(dict(base, takeoff=None))
        with self.assertRaises(ValueError):
            validate_spec(dict(base, waypoints=[]))


class ReportTests(unittest.TestCase):
    def test_scale_uses_single_consistent_conversion(self):
        for k in (.00023, .09, 1.2, 9.3, 35):
            m = _nice_m(k)
            self.assertTrue(52 <= k*m <= 135)

    def test_collision_guard_covers_lines_not_just_endpoints(self):
        box = (1,1,3,3)
        self.assertTrue(_line_touches_box((0,2),(5,2),box))
        self.assertTrue(_line_touches_box((0,0),(5,5),box))
        self.assertFalse(_line_touches_box((3.1,0),(3.1,5),box))

    def test_rotation_changes_drawing_not_enu(self):
        spec = pure_source_functions()["make_spec"](config(h_dms="110E,30N"))
        a = Geo(spec, 0, (120,300,700,600))
        b = Geo(spec, 225, (120,300,700,600))
        self.assertEqual(a.en,b.en)
        self.assertNotEqual(a.rot,b.rot)

    def test_blueprint_angles_stay_true_north_after_rotation(self):
        spec = {"takeoff":{"lat":30.0,"lon":110.0}, "closed":False,
                "waypoints":[{"lat":30.0,"lon":110.0},{"lat":30.0002,"lon":110.0002}]}
        labels = []
        for degrees in (0, 72, 225):
            geo = Geo(spec, degrees, (80,150,800,700))
            with patch("preview_styles._rot_label", return_value=(72,24)) as mock:
                edge_labels(None,geo,spec)
                self.assertEqual(mock.call_count,1)
                labels.append(mock.call_args.args[3])
        self.assertEqual(labels,[labels[0]]*3)
        self.assertIn("·",labels[0])

    def test_report_renders_a_real_png(self):
        spec = pure_source_functions()["make_spec"](config(h_dms="110E,30N"))
        with tempfile.TemporaryDirectory() as d:
            image = Path(d) / "geometry.png"
            render(spec, image, style="report", compass="SWE", wind=42)
            with Image.open(image) as picture:
                self.assertEqual((picture.format,picture.size),("PNG",(1280,884)))
                picture.verify()


if __name__ == "__main__":
    unittest.main()
