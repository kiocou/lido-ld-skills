"""Fixed-turn/hold encoding from original samples: 4th speed 178 + hold 93."""
from pathlib import Path
import sys, unittest
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"scripts"))
from route_sequence import check_observed_import_loss
import ld_route as G

def sample(turn="loiterCooperation", seconds=5.0, closed=True):
    H={"lat":30.001,"lon":110.001,"height":0,"horSpeed":0,"verSpeed":0}
    pts=[G._pt(100,H["lat"],H["lon"],H["height"],H["horSpeed"],H["verSpeed"],0.0,"cooperation")]
    for i,(lat,lon) in enumerate(((30.0,110.0),(30.0,110.0002),(30.0002,110.0))):
        pts.append(G._pt(101+i,lat,lon,90,4,2,seconds,turn))
    o={"cTakeOffHeight":10.0,"missionItems":[],"routeDesign":{"version":1,"missionSequence":[],"points":pts,
       "takeoff":None,"landing":None,"geometry":{},"closed":closed,"enter":1,"end":0,"over":"rtl","loop":[0,1,1,"all"]}}
    G.rebuild(o); return o

class FixedTurnHoldEncoding(unittest.TestCase):
    def test_guard_allows(self):
        self.assertIsNone(check_observed_import_loss(True,[{"require":{"turn":"loiterCooperation","delay":5}}]))

    def test_loiter_closed_matches_original_26(self):
        from collections import Counter
        o=sample("loiterCooperation",5.0); c=Counter(x["mavCmd"] for x in o["missionItems"])
        self.assertEqual(len(o["missionItems"]),26)
        self.assertEqual((c[178],c[16],c[93],c[20]),(16,5,4,1))
        self.assertNotIn(115,c)
        extra=[x for x in o["missionItems"] if x["mavCmd"]==178 and x["param1"]==0.0 and x["param2"]==-1.0]
        self.assertEqual(len(extra),4)
        self.assertEqual([x["param1"] for x in o["missionItems"] if x["mavCmd"]==93],[5.0]*4)

    def test_no_turn_modes(self):
        o=sample("noCooperation"); extra=[x for x in o["missionItems"] if x["mavCmd"]==178 and x["param2"]==-1.0]
        self.assertEqual(set(x["param1"] for x in extra),{1.0})
        o=sample("adjustCooperation",0.0); extra=[x for x in o["missionItems"] if x["mavCmd"]==178 and x["param2"]==-1.0]
        self.assertEqual(set(x["param1"] for x in extra),{2.0})

    def test_stop_turn_has_no_extra_178(self):
        o=sample("stop",1.0); extra=[x for x in o["missionItems"] if x["mavCmd"]==178 and x["param2"]==-1.0]
        self.assertEqual(extra,[])

    def test_audit_accepts_5s(self):
        import check_fixed_stop_sample as C
        self.assertTrue(C.audit(sample("loiterCooperation",5.0))["static_consistency_ok"])
if __name__=="__main__": unittest.main()
