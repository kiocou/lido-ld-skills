import copy
import importlib.util
import unittest
from pathlib import Path

src = Path(__file__).resolve().parents[1] / "scripts" / "check_reexport_pair.py"
spec = importlib.util.spec_from_file_location("check_reexport_pair", src)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def payload():
    tasks = [{"setting": "first"}, {"setting": "last"}]
    return {"missionItems": copy.deepcopy(tasks), "routeDesign": {
        "closed": True, "loop": [0, 1, 1, "all"], "missionSequence": copy.deepcopy(tasks),
        "points": [{"id": 1, "commands": []}, {"id": 2, "commands": [1, 2, 3, 4]}],
    }}


class ReexportComparison(unittest.TestCase):
    def test_equal_payload_does_not_imply_vendor_import(self):
        self.assertEqual(validator.compare(payload(), payload()), {
            "exact_payload_match": True, "waypoints": 1, "mission_items": 2,
            "ground_station_import_tested": False,
        })

    def test_stripped_design_records_fail(self):
        candidate = payload()
        candidate["routeDesign"]["points"][1]["commands"] = []
        with self.assertRaisesRegex(ValueError, "不一致"):
            validator.compare(payload(), candidate)

    def test_changed_mode_in_settings_fails(self):
        original = payload()
        original["routeDesign"]["points"][1]["turn"] = "stop"
        candidate = copy.deepcopy(original)
        candidate["routeDesign"]["points"][1]["turn"] = "noCooperation"
        with self.assertRaisesRegex(ValueError, "不一致"):
            validator.compare(original, candidate)

    def test_changed_tasks_with_same_geometry_fail(self):
        candidate = payload()
        candidate["missionItems"][1]["setting"] = "changed"
        candidate["routeDesign"]["missionSequence"] = copy.deepcopy(candidate["missionItems"])
        with self.assertRaisesRegex(ValueError, "不一致"):
            validator.compare(payload(), candidate)

    def test_internally_inconsistent_task_cannot_pass(self):
        snapshot = payload()
        snapshot["routeDesign"]["missionSequence"].pop()
        with self.assertRaisesRegex(ValueError, "不一致"):
            validator.compare(snapshot, snapshot)

    def test_duplicate_h_record_id_cannot_pass(self):
        snapshot = payload()
        snapshot["routeDesign"]["points"][0]["id"] = 2
        with self.assertRaisesRegex(ValueError, "缺失或重复"):
            validator.compare(snapshot, snapshot)

    def test_change_in_field_numeric_type_fails(self):
        candidate = payload()
        candidate["routeDesign"]["points"][1]["commands"][0] = 1.0
        with self.assertRaisesRegex(ValueError, "类型"):
            validator.compare(payload(), candidate)
