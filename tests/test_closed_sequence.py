"""Check the observed closed/open sequence shape without reading native files."""
import ast
import copy
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"scripts"))
from route_sequence import NO_REPEAT, route_order, validate_enter_end_over, validate_loop


def pure_rebuild():
    # Only evaluate the ordinary geometry and data-assembly definitions.
    p=ROOT/"scripts"/"ld_route.py"
    source=ast.parse(p.read_text(encoding="utf-8"))
    names={"_ecef","enu","_nav","_climb_stop","_spd","_hold93","_turn178","_yaw115",
           "_jump177","_zero16","_land21","_delay112","_loiter19","_emit_wp","rebuild"}
    definitions=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in names]
    scope={"math":math,"copy":copy,"NO_REPEAT":NO_REPEAT,"route_order":route_order,
           "validate_loop":validate_loop,"validate_enter_end_over":validate_enter_end_over,
           "_A":6378137.0,"_E2":(1/(298.257223563))*(2-1/(298.257223563)),
           "RTL":{"mavCmd":20,"x":0,"y":0}}
    exec(compile(ast.Module(body=definitions,type_ignores=[]),str(p),"exec"),scope)
    return scope["rebuild"]


def example(closed=True,loop=None,home_matches_first=False):
    h=(30.001,110.001) if not home_matches_first else (30.0,110.0)
    points=[]
    for i,(lat,lon) in enumerate((h,(30.0,110.0),(30.0,110.0002),(30.0002,110.0))):
        points.append({"id":i+100,"lat":lat,"lon":lon,"height":0 if i==0 else 90,
                       "horSpeed":0 if i==0 else 4,"verSpeed":0 if i==0 else 2,
                       "require":{"delay":5 if i else 0,"turn":"loiterCooperation" if i else "cooperation"}})
    r={"points":points,"closed":closed}
    if loop is not None:
        r["loop"]=loop
    return {"routeDesign":r}


def nav_roles(data):
    points=data["routeDesign"]["points"]
    lookup={(int(p["lat"]*1e7),int(p["lon"]*1e7)):i for i,p in enumerate(points)}
    return [lookup[(int(cmd["x"]),int(cmd["y"]))]
            for cmd in data["missionItems"] if cmd["mavCmd"]==16]


class NativeClosureGeometryTests(unittest.TestCase):
    def test_canonical_closed_once_order_does_not_repeat_design_point(self):
        result=pure_rebuild()(example())
        design=result["routeDesign"]
        self.assertEqual(nav_roles(result),[0,1,2,3,1])
        self.assertEqual(design["missionSequence"],result["missionItems"])
        self.assertEqual(len(design["points"]),4)
        self.assertEqual(design["loop"],list(NO_REPEAT))
        self.assertTrue(design["closed"])
        self.assertEqual([p["id"] for p in design["geometry"]["coordinates"]],[101,102,103])

    def test_closing_leg_reuses_first_waypoint_speed_and_height(self):
        result=pure_rebuild()(example())
        queue=result["missionItems"]
        self.assertEqual(queue[1:7],queue[-7:-1])
        self.assertEqual([q for q in queue if q["mavCmd"]==16][-1]["z"],90)

    def test_geometric_origin_is_first_waypoint_and_H_remains_separate(self):
        data=pure_rebuild()(example())
        design=data["routeDesign"]
        home,first=design["points"][:2]
        self.assertNotEqual((home["lat"],home["lon"]),(first["lat"],first["lon"]))
        self.assertEqual(design["geometry"]["frame"]["origin"],
                         {"latitude":first["lat"],"longitude":first["lon"]})
        self.assertEqual(design["geometry"]["coordinates"][0]["planar"],[0.0,0.0])
        self.assertEqual(data["missionItems"][0]["z"],0)

    def test_coincident_H_still_has_its_own_row(self):
        data=pure_rebuild()(example(home_matches_first=True))
        points=data["routeDesign"]["points"]
        self.assertNotEqual(points[0]["id"],points[1]["id"])
        self.assertEqual(len(points),4)
        self.assertEqual(len(data["routeDesign"]["geometry"]["coordinates"]),3)

    def test_open_route_preserves_previous_sequence_and_origin(self):
        data=pure_rebuild()(example(closed=False))
        self.assertEqual(nav_roles(data),[0,1,2,3])
        self.assertEqual(data["routeDesign"]["geometry"]["frame"]["origin"],
                         {"latitude":30.001,"longitude":110.001})
        self.assertFalse(data["routeDesign"]["closed"])

    def test_untested_loop_modes_are_not_silently_changed(self):
        for closed in (True,False):
            for loop in ([1,1,1,"all"],[2,1,1,"all"],[0,4,1,"all"],[False,1,1,"all"],"loop"):
                with self.subTest(closed=closed,loop=loop),self.assertRaisesRegex(ValueError,"循环"):
                    pure_rebuild()(example(closed=closed,loop=loop))

    def test_unsupported_closure_count_and_ambiguous_flags_stop(self):
        with self.assertRaisesRegex(ValueError,"至少"):
            route_order(3,True,NO_REPEAT)
        with self.assertRaisesRegex(ValueError,"布尔值"):
            route_order(4,"false",NO_REPEAT)
        self.assertEqual(route_order(3,False,NO_REPEAT),((1,2),0))

    def test_task_coordinate_quantization_matches_native_integer_conversion(self):
        source=example()
        source["routeDesign"]["points"][1]["lat"]=30.00000009
        source["routeDesign"]["points"][1]["lon"]=110.00000009
        result=pure_rebuild()(source)
        queue=[q for q in result["missionItems"] if q["mavCmd"]==16]
        self.assertEqual((queue[1]["x"],queue[1]["y"]),(300000000,1100000000))
        self.assertEqual(queue[1],queue[-1])

    def test_design_conditions_are_not_overwritten(self):
        result=pure_rebuild()(example())
        points=result["routeDesign"]["points"]
        self.assertEqual([(p["require"]["delay"],p["require"]["turn"]) for p in points[1:]],
                         [(5,"loiterCooperation")]*3)


if __name__=="__main__":
    unittest.main()