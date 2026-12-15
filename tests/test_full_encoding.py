"""Full native encoding tests verified against LingDongGS virtual-desktop exports."""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ld_route as G
from route_sequence import LOOP_INFINITE, NO_REPEAT, validate_enter_end_over, validate_loop


def make_obj(closed=True, loop=None, enter=1, end=0, over="rtl", wp_overrides=None):
    pts = [G._pt(100, 28.6583333, 115.9422222, 0.0, 0.0, 0.0, 0.0, "cooperation")]
    coords = [
        (28.6519705, 115.9422222, 20.0),
        (28.6506208, 115.9395625, 30.0),
        (28.6529586, 115.9380269, 25.0),
        (28.6543083, 115.9406866, 20.0),
    ]
    for i, (lat, lon, z) in enumerate(coords, 1):
        ov = (wp_overrides or {}).get(i, {})
        pts.append(G._pt(
            100 + i, lat, lon, z,
            ov.get("hspeed", 2.0), ov.get("vspeed", 2.0),
            ov.get("delay", 2.0), ov.get("turn", "stop"),
            ov.get("climb", "cooperation"),
            ov.get("stopYaw"), ov.get("flightYaw"),
        ))
    obj = {
        "cTakeOffHeight": 10.0,
        "missionItems": [],
        "routeDesign": {
            "version": 1, "missionSequence": [], "points": pts,
            "takeoff": None, "landing": None, "geometry": {},
            "closed": closed, "enter": enter, "end": end, "over": over,
            "loop": list(NO_REPEAT) if loop is None else list(loop),
        },
    }
    return G.rebuild(obj)


class FullNativeEncodingTests(unittest.TestCase):
    def test_loop_all_and_infinite(self):
        for cnt in (1, 2, 3, LOOP_INFINITE):
            with self.subTest(cnt=cnt):
                o = make_obj(closed=True, loop=[cnt, 1, 4, "all"])
                items = o["missionItems"]
                self.assertEqual(len(items), 29)
                self.assertEqual(items[21]["mavCmd"], 177)
                self.assertEqual((items[21]["param1"], items[21]["param2"]), (1.0, float(cnt)))
                self.assertEqual(items[22]["mavCmd"], 16)
                self.assertEqual((items[22]["x"], items[22]["y"], items[22]["z"]), (0, 0, 0.0))

    def test_loop_partial_jump_target_and_position(self):
        o = make_obj(closed=False, loop=[3, 2, 3, "partial"])
        items = o["missionItems"]
        # wp1 occupies [1..5], wp2 starts at index 6, wp3 occupies [11..15], jump sits at [16..17]
        self.assertEqual(len(items), 24)
        self.assertEqual(items[16]["mavCmd"], 177)
        self.assertEqual((items[16]["param1"], items[16]["param2"]), (6.0, 3.0))
        self.assertEqual(items[17]["mavCmd"], 16)
        self.assertEqual((items[17]["x"], items[17]["y"]), (0, 0))

    def test_loop_validation_rejects_invalid(self):
        for bad in ([100, 1, 4, "all"], [2, 3, 3, "partial"], [2, 4, 2, "partial"],
                    [2, 1, 5, "all"], [1, 1, 4, "bogus"], [-1, 1, 4, "all"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_loop(bad, 4)

    def test_climb_stop_inserts_zero_xy_cmd16_before_waypoint(self):
        o = make_obj(closed=True, wp_overrides={2: {"climb": "stop"}})
        items = o["missionItems"]
        self.assertEqual(len(items), 28)
        # wp2 block starts at 6: 3x178 [6..8], climb16 [9], nav16 [10], hold93 [11]
        self.assertEqual(items[9]["mavCmd"], 16)
        self.assertEqual((items[9]["x"], items[9]["y"], items[9]["z"]), (0, 0, 30.0))
        self.assertEqual(items[10]["mavCmd"], 16)
        self.assertEqual(items[10]["z"], 30.0)
        self.assertNotEqual(items[10]["x"], 0)

    def test_flight_yaw_and_stop_yaw_encoding(self):
        o = make_obj(closed=True, wp_overrides={1: {"flightYaw": 90.0}})
        items = o["missionItems"]
        self.assertEqual(items[4]["mavCmd"], 115)
        self.assertEqual((items[4]["param1"], items[4]["param2"]), (90.0, 60.0))
        self.assertEqual(items[5]["mavCmd"], 16)

        o2 = make_obj(closed=True, wp_overrides={2: {"stopYaw": 120.0, "delay": 3.5}})
        items2 = o2["missionItems"]
        # wp2 nav at 9, stopYaw 115 at 10 (p2=65), hold93 at 11 (3.5 + 3.0 = 6.5)
        self.assertEqual(items2[10]["mavCmd"], 115)
        self.assertEqual((items2[10]["param1"], items2[10]["param2"]), (120.0, 65.0))
        self.assertEqual(items2[11]["mavCmd"], 93)
        self.assertAlmostEqual(items2[11]["param1"], 6.5)

    def test_ultimate_combo_exact_order(self):
        o = make_obj(closed=True, wp_overrides={1: {
            "flightYaw": 90.0, "turn": "loiterCooperation", "delay": 2.5,
            "stopYaw": 65.0, "climb": "stop",
        }})
        items = o["missionItems"]
        self.assertEqual(len(items), 35)
        # wp1 block [1..9]: 3x178, climb16(0,0,20), yaw115(90,60), turn178(0,-1,-1), nav16, yaw115(65,65), hold93(5.5)
        self.assertEqual([it["mavCmd"] for it in items[1:10]], [178, 178, 178, 16, 115, 178, 16, 115, 93])
        self.assertEqual((items[4]["x"], items[4]["y"], items[4]["z"]), (0, 0, 20.0))
        self.assertEqual((items[5]["param1"], items[5]["param2"]), (90.0, 60.0))
        self.assertEqual((items[6]["param1"], items[6]["param2"]), (0.0, -1.0))
        self.assertEqual((items[8]["param1"], items[8]["param2"]), (65.0, 65.0))
        self.assertAlmostEqual(items[9]["param1"], 5.5)
        # Closed repeat of wp1 at [25..33] must match identically
        self.assertEqual(items[1:10], items[25:34])

    def test_spd_param3_constant_minus_two_even_when_vspeed_not_two(self):
        o = make_obj(closed=True, wp_overrides={1: {"hspeed": 5.0, "vspeed": 3.0}})
        spds = [it for it in o["missionItems"][1:4]]
        self.assertEqual([(it["param1"], it["param2"], it["param3"]) for it in spds],
                         [(1.0, 5.0, -2.0), (2.0, 3.0, -2.0), (3.0, 3.0, -2.0)])

    def test_over_loiter_and_end_waypoint_and_enter_jump(self):
        o_loiter = make_obj(closed=True, over="loiter")
        self.assertEqual(o_loiter["missionItems"][-1]["mavCmd"], 19)
        self.assertEqual(o_loiter["missionItems"][-1]["param1"], 600.0)

        o_end = make_obj(closed=True, end=2, over="rtl")
        self.assertEqual([it["mavCmd"] for it in o_end["missionItems"][-5:]], [178, 178, 178, 21, 112])
        self.assertAlmostEqual(o_end["missionItems"][-1]["param1"], 0.02)

        o_enter2 = make_obj(closed=True, enter=2)
        self.assertEqual(o_enter2["missionItems"][1]["mavCmd"], 177)
        self.assertEqual((o_enter2["missionItems"][1]["param1"], o_enter2["missionItems"][1]["param2"]), (7.0, 1.0))

        o_enter0 = make_obj(closed=True, enter=0)
        self.assertEqual(o_enter0["missionItems"][1]["mavCmd"], 177)
        self.assertEqual((o_enter0["missionItems"][1]["param1"], o_enter0["missionItems"][1]["param2"]), (2.0, 1.0))

    def test_parse_loop_cli_formats(self):
        self.assertEqual(G.parse_loop("不循环", 4), [0, 1, 1, "all"])
        self.assertEqual(G.parse_loop("2", 4), [2, 1, 4, "all"])
        self.assertEqual(G.parse_loop("无限", 4), [50, 1, 4, "all"])
        self.assertEqual(G.parse_loop("3,2,4", 4), [3, 2, 4, "partial"])
        self.assertEqual(G.parse_loop("infinite,2,4", 4), [50, 2, 4, "partial"])

    def test_cli_make_and_edit_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            spec = G.make_spec({
                "shape": "square", "lat": 31.23, "lon": 121.47, "size": 50, "n": 4,
                "alt": 30, "hspeed": 4, "vspeed": 2, "closed": True,
                "turn": "定点转弯", "delay": 2.5, "climb": "定点爬升",
                "flight_yaw": 90, "stop_yaw": 65, "loop": "2", "over": "就地悬停",
            })
            spec_p = Path(td) / "s.json"
            ld1 = Path(td) / "a.ld"
            ld2 = Path(td) / "b.ld"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            r1 = subprocess.run([sys.executable, str(ROOT / "scripts" / "ld_route.py"), "make", str(spec_p), str(ld1)],
                                capture_output=True, text=True)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            d1 = G.decrypt_ld(ld1)
            self.assertEqual(d1["routeDesign"]["loop"], [2, 1, 4, "all"])
            self.assertEqual(d1["routeDesign"]["over"], "loiter")
            self.assertEqual(d1["routeDesign"]["points"][1]["require"]["climb"], "stop")
            self.assertEqual(d1["routeDesign"]["points"][1]["require"]["stopYaw"], 65.0)
            self.assertEqual(d1["routeDesign"]["points"][1]["require"]["flightYaw"], 90.0)

            r2 = subprocess.run([
                sys.executable, str(ROOT / "scripts" / "ld_route.py"), "edit", str(ld1), str(ld2),
                "--loop", "3,2,4", "--over", "rtl", "--end", "2", "--enter", "3",
                "--climb-all", "协调爬升", "--flight-yaw-all", "不指定", "--stop-yaw-all", "180",
            ], capture_output=True, text=True)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            d2 = G.decrypt_ld(ld2)
            self.assertEqual(d2["routeDesign"]["loop"], [3, 2, 4, "partial"])
            self.assertEqual(d2["routeDesign"]["over"], "rtl")
            self.assertEqual(d2["routeDesign"]["end"], 2)
            self.assertEqual(d2["routeDesign"]["enter"], 3)
            self.assertEqual(d2["routeDesign"]["points"][1]["require"]["climb"], "cooperation")
            self.assertIsNone(d2["routeDesign"]["points"][1]["require"]["flightYaw"])
            self.assertEqual(d2["routeDesign"]["points"][1]["require"]["stopYaw"], 180.0)

    def test_regression_against_all_native_samples_if_present(self):
        sample_root = Path(r"D:\Users\kioco\Desktop\ld-temp\原版样本")
        if not sample_root.is_dir():
            self.skipTest("Native sample archive not present on this machine")
        count = 0
        for p in sorted(sample_root.rglob("*.ld")):
            orig = G.decrypt_ld(p)
            rebuilt = G.rebuild(copy.deepcopy(orig))
            with self.subTest(sample=str(p.relative_to(sample_root))):
                self.assertEqual(rebuilt["missionItems"], orig["missionItems"])
            count += 1
        self.assertGreaterEqual(count, 40)


if __name__ == "__main__":
    unittest.main()
