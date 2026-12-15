"""Synthetic PNG/JSON checks. No original route-file workflow is imported."""
import argparse
import ast
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"scripts"))

import preview_outputs as outputs
from preview_styles import render
from route_validation import validate_spec
from test_preview_validation import pure_source_functions


def write_png(path):
    Image.new("RGB",(12,8),"white").save(path)


class PreviewOutputsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="预览 测试 ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/"图 和 路径").mkdir()
        self.spec_file = self.root/"路线.json"
        self.png_file = self.root/"图 和 路径"/"预览.png"
        self.data = {"name":"测试","value":3}

    def assert_no_temporary_output(self):
        self.assertEqual(list(self.root.rglob(".ld-preview-*")),[])

    def test_success_across_two_directories(self):
        spec, image = outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,write_png)
        self.assertEqual((spec,image),(self.spec_file.resolve(),self.png_file.resolve()))
        self.assertEqual(json.loads(self.spec_file.read_text(encoding="utf-8")),self.data)
        with Image.open(self.png_file) as proof:
            self.assertEqual((proof.format,proof.size),("PNG",(12,8)))
            proof.verify()
        self.assert_no_temporary_output()

    def test_default_keeps_existing_pair_and_does_not_render(self):
        self.spec_file.write_text("old-JSON",encoding="utf-8")
        self.png_file.write_bytes(b"old-PNG")
        with patch.object(sys.modules[__name__],"write_png",side_effect=OSError("renderer failure")) as fn:
            with self.assertRaisesRegex(outputs.PreviewOutputError,"不会覆盖"):
                outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,fn)
            fn.assert_not_called()
        self.assertEqual(self.spec_file.read_text(encoding="utf-8"),"old-JSON")
        self.assertEqual(self.png_file.read_bytes(),b"old-PNG")
        self.assert_no_temporary_output()

    def test_existing_png_does_not_publish_a_new_json(self):
        self.png_file.write_bytes(b"old")
        with self.assertRaisesRegex(outputs.PreviewOutputError,"不会覆盖"):
            outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,write_png)
        self.assertEqual(self.png_file.read_bytes(),b"old")
        self.assertFalse(self.spec_file.exists())
        self.assert_no_temporary_output()

    def test_rendering_failure_cleans_temp_and_retry_works(self):
        def bad_render(path):
            path.write_bytes(b"unfinished")
            raise RuntimeError("font unavailable")
        with self.assertRaisesRegex(outputs.PreviewOutputError,"font unavailable"):
            outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,bad_render)
        self.assertFalse(self.spec_file.exists())
        self.assertFalse(self.png_file.exists())
        self.assert_no_temporary_output()
        outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,write_png)
        self.assertTrue(self.spec_file.exists())
        self.assertTrue(self.png_file.exists())
        self.assert_no_temporary_output()

    def test_non_png_is_rejected(self):
        def bad_file(path):
            Image.new("RGB",(12,8),"white").save(path,format="JPEG")
        with self.assertRaisesRegex(outputs.PreviewOutputError,"PNG"):
            outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,bad_file)
        self.assertFalse(self.spec_file.exists())
        self.assertFalse(self.png_file.exists())
        self.assert_no_temporary_output()

    def test_truncated_png_is_not_published(self):
        def truncate(path):
            write_png(path)
            path.write_bytes(path.read_bytes()[:-15])
        with self.assertRaises(outputs.PreviewOutputError):
            outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,truncate)
        self.assertFalse(self.spec_file.exists())
        self.assertFalse(self.png_file.exists())
        self.assert_no_temporary_output()

    def test_second_publish_collision_rolls_back_png_but_preserves_other_file(self):
        real=outputs._publish_new
        def stepping_in(staged,final):
            if final==self.spec_file:
                final.write_text("another producer",encoding="utf-8")
            real(staged,final)
        with patch.object(outputs,"_publish_new",side_effect=stepping_in):
            with self.assertRaisesRegex(outputs.PreviewOutputError,"另一操作"):
                outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,write_png)
        self.assertEqual(self.spec_file.read_text(encoding="utf-8"),"another producer")
        self.assertFalse(self.png_file.exists())
        self.assert_no_temporary_output()

    def test_second_publish_error_keeps_replaced_png_from_another_producer(self):
        real=outputs._publish_new
        def replacing(staged,final):
            if final==self.spec_file:
                (self.png_file).rename(self.root/"first-producer.png")
                self.png_file.write_bytes(b"new producer")
                raise OSError("second publish failed")
            real(staged,final)
        with patch.object(outputs,"_publish_new",side_effect=replacing):
            with self.assertRaisesRegex(OSError,"second publish failed"):
                outputs.publish_preview_pair(self.data,self.spec_file,self.png_file,write_png)
        self.assertEqual(self.png_file.read_bytes(),b"new producer")
        self.assertFalse(self.spec_file.exists())
        self.assert_no_temporary_output()

    def test_distinct_names_and_png_suffix_are_required(self):
        with self.assertRaisesRegex(outputs.PreviewOutputError,"不同"):
            outputs.publish_preview_pair(self.data,self.png_file,self.png_file,write_png)
        with self.assertRaisesRegex(outputs.PreviewOutputError,".png"):
            outputs.publish_preview_pair(self.data,self.spec_file,self.root/"x.jpg",write_png)
        self.assert_no_temporary_output()

    def test_nonfinite_json_leaves_no_output(self):
        with self.assertRaisesRegex(outputs.PreviewOutputError,"JSON"):
            outputs.publish_preview_pair({"x":float("nan")},self.spec_file,self.png_file,write_png)
        self.assertFalse(self.spec_file.exists())
        self.assertFalse(self.png_file.exists())
        self.assert_no_temporary_output()

    def test_plan_wires_pure_geometry_and_real_renderer_without_native_code(self):
        path=ROOT/"scripts"/"ld_route.py"
        tree=ast.parse(path.read_text(encoding="utf-8"))
        main=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=="main")
        # Extract only the CLI dispatcher, then take only its benign 'plan' path.
        # Native read/write functions are not available in this namespace.
        scope=pure_source_functions()
        scope.update(argparse=argparse, json=json, Path=Path, sys=sys,
                     validate_spec=validate_spec,
                     publish_preview_pair=outputs.publish_preview_pair,
                     _build_only=lambda spec: spec,summary=lambda spec: {"waypoints":len(spec["waypoints"])},
                     render_png=render)
        source=compile(ast.Module(body=[main],type_ignores=[]),str(path),"exec")
        exec(source,scope)
        args=["ld_route","plan","--shape","triangle","--h-dms","110E,30N","--lat","30","--lon","110",
              "--spec",str(self.spec_file),"--preview",str(self.png_file)]
        with patch.object(sys,"argv",args),redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(scope["main"](),0)
        parsed=json.loads(self.spec_file.read_text(encoding="utf-8"))
        self.assertEqual(parsed["takeoff"]["lat"],30)
        self.assertEqual(len(parsed["waypoints"]),3)
        self.assertIn('"waypoints": 3',stdout.getvalue())
        with Image.open(self.png_file) as image:
            self.assertEqual(image.size,(1280,884))
            image.verify()
        self.assert_no_temporary_output()


if __name__=="__main__":
    unittest.main()
