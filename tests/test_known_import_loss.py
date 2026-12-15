"""New fixed-turn/hold encoding is generated explicitly (mission items 115+93)."""
import copy
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"scripts"))
from route_sequence import check_observed_import_loss
import ld_route as G


def sample(seconds=5.0):
    H={"lat":30.001,"lon":110.001,"height":0,"horSpeed":0,"verSpeed":0}
    pts=[G._pt(100,H["lat"],H["lon"],H["height"],H["horSpeed"],H["verSpeed"],0.0,"cooperation")]
    for i,(lat,lon) in enumerate(((30.0,110.0),(30.0,110.0002),(30.0002,110.0))):
        pts.append(G._pt(101+i,lat,lon,90,4,2,seconds,"loiterCooperation"))
    o={"cTakeOffHeight":10.0,"missionItems":[],"routeDesign":{"version":1,"missionSequence":[],"points":pts,
       "takeoff":None,"landing":None,"geometry":{},"closed":True,"enter":1,"end":0,"over":"rtl","loop":[0,1,1,"all"]}}
    G.rebuild(o); return o


class FixedTurnHoldEncoding(unittest.TestCase):
    def test_guard_allows_closed_fixed_hold_now_that_encoding_exists(self):
        self.assertIsNone(check_observed_import_loss(True,[{"require":{"turn":"loiterCooperation","delay":5}}]))

    def test_closed_sample_matches_native_26_record_shape(self):
        from collections import Counter
        o=sample(5.0); c=Counter(x["mavCmd"] for x in o["missionItems"])
        self.assertEqual(len(o["missionItems"]),26)
        self.assertEqual(c[178],12); self.assertEqual(c[16],5); self.assertEqual(c[115],4); self.assertEqual(c[93],4); self.assertEqual(c[20],1)
        holds=[x["param1"] for x in o["missionItems"] if x["mavCmd"]==93]
        self.assertEqual(holds,[5.0,5.0,5.0,5.0])
        marks=[x["param1"] for x in o["missionItems"] if x["mavCmd"]==115]
        self.assertEqual(marks,[65.0,65.0,65.0,65.0])

    def test_open_route_has_holds_per_visit_without_closing_repeat(self):
        o=sample(2.5); o["routeDesign"]["closed"]=False; G.rebuild(o)
        # 3 waypoints, no closing repeat: H + 3*(3+1+1+1) + RTL = 20
        self.assertEqual(len(o["missionItems"]),20)

    def test_audit_function_accepts_our_5s_closed_sample(self):
        import check_fixed_stop_sample as C
        r=C.audit(sample(5.0))
        self.assertTrue(r["static_consistency_ok"])

if __name__=="__main__":
    unittest.main()
