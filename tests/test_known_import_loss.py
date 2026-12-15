"""A targeted no-output gate for a confirmed loss of advanced classroom data."""
import ast
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"scripts"))
from route_sequence import check_observed_import_loss


def point(turn="loiterCooperation",delay=5):
    return {"turn":turn,"delay":delay}


class KnownLossTests(unittest.TestCase):
    def test_closing_and_fixed_turn_hold_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"航点 2、3"):
            check_observed_import_loss(True,[
                point("cooperation",0),point(),point("定点转弯",1.5)
            ])

    def test_edit_rows_are_checked_without_counting_H(self):
        rows=[{"require":point()}, {"require":point("cooperation",0)}]
        with self.assertRaisesRegex(ValueError,"航点 1"):
            check_observed_import_loss(True,rows)

    def test_ordinary_closed_choices_not_disabled(self):
        for other in (point("cooperation",0),point("loiterCooperation",0),point("cooperation",2)):
            check_observed_import_loss(True,[other])

    def test_open_routes_are_not_blocked_by_this_guard(self):
        check_observed_import_loss(False,[point()])

    def test_no_mutations_when_guard_reports(self):
        data=[point()]
        with self.assertRaises(ValueError):
            check_observed_import_loss(True,data)
        self.assertEqual(data,[point()])

    def test_CLI_only_calls_gate_in_native_output_flows(self):
        src=ast.parse((ROOT/"scripts"/"ld_route.py").read_text())
        main=next(n for n in src.body if isinstance(n,ast.FunctionDef) and n.name=="main")
        blocks={}
        for n in main.body:
            if not isinstance(n,ast.If):
                continue
            if any(isinstance(v,ast.Attribute) and v.attr=="cmd" for v in ast.walk(n.test)):
                for value in ast.walk(n.test):
                    if isinstance(value,ast.Constant) and isinstance(value.value,str):
                        blocks[value.value]=n
        for cmd in ("make","edit","plan"):
            calls=[x for x in ast.walk(blocks[cmd])
                if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=="check_observed_import_loss"]
            self.assertEqual(len(calls),0 if cmd=="plan" else 1)


if __name__=="__main__":
    unittest.main()
