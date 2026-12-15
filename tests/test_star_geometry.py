"""Geometry-only star regressions; no real map or native file I/O."""

import ast
import math
import unittest
from pathlib import Path

source = Path(__file__).resolve().parent.parent / "scripts" / "ld_route.py"
tree = ast.parse(source.read_text(encoding="utf-8"))
shape = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "shape_enu")
namespace = {"math": math}
exec(compile(ast.Module(body=[shape], type_ignores=[]), str(source), "exec"), namespace)


class StarGeometry(unittest.TestCase):
    def test_five_tips_alternate_all_the_way_around_the_center(self):
        star = namespace["shape_enu"]("star", 20, 10)
        self.assertEqual(len(star), 10)
        self.assertAlmostEqual(math.fsum(x for x, _ in star), 0)
        self.assertAlmostEqual(math.fsum(y for _, y in star), 0)
        for i, point in enumerate(star):
            self.assertAlmostEqual(math.hypot(*point), 20 if i % 2 == 0 else 7.6)
        lengths = [math.dist(point, star[(i + 1) % 10]) for i, point in enumerate(star)]
        self.assertLess(max(lengths) - min(lengths), 1e-9)
        self.assertEqual(len({(round(x, 7), round(y, 7)) for x, y in star}), 10)

    def test_odd_or_too_few_vertices_are_rejected(self):
        for count in (4, 9, 11):
            with self.subTest(count=count), self.assertRaises(ValueError):
                namespace["shape_enu"]("star", 20, count)
