#!/usr/bin/env python3
"""Export-specific tests: installer and publication checks, all in temporary directories."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

install=load("project_installer",ROOT/"install.py")
privacy=load("publication_scanner",ROOT/"scripts/check_publication.py")

class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="dsh-project-test-")
        self.root=Path(self.temp.name)
        self.source=self.root/"checkout";self.source.mkdir()
        (self.source/".git").mkdir()
        (self.source/"package.json").write_text(json.dumps({"name":"fixture","version":"0.0.0"}))
    def tearDown(self):
        self.temp.cleanup()
    def args(self,**override):
        values=dict(source_repo=self.source,ops_home=self.root/"ops",state_home=self.root/"private-state",
                    bin_dir=self.root/"commands",data_home=self.root/"application-data",
                    service="fixture-service",prefix=Path(sys.executable).parent.parent,
                    disable_hooks=False,apply=False)
        values.update(override)
        return argparse.Namespace(**values)
    def test_default_cli_is_plan_only(self):
        result=subprocess.run([sys.executable,str(ROOT/"install.py"),"--source-repo",str(self.source),
            "--ops-home",str(self.root/"ops"),"--state-home",str(self.root/"state"),
            "--bin-dir",str(self.root/"commands"),"--data-home",str(self.root/"data")],
            text=True,capture_output=True,check=True)
        self.assertEqual(json.loads(result.stdout)["mode"],"plan-only")
        self.assertFalse((self.root/"ops").exists())
        self.assertFalse((self.root/"commands").exists())
    def test_apply_creates_separate_source_and_no_service(self):
        config=install.plan(self.args())
        install.apply(config)
        destination=self.root/"ops"
        self.assertTrue((destination/"native/fence/dsh-fence.c").is_file())
        self.assertTrue((destination/"compat/build/platform-shim.cjs").is_file())
        self.assertTrue((destination/"examples/generated-runit/run").is_file())
        self.assertFalse((destination/"current").exists())
        wrapper=(self.root/"commands/dsh-update").read_text()
        self.assertIn("DSH_OPS_HOME",wrapper)
        self.assertNotIn("DSH_LEFTHOOK_TERMUX_BIN",wrapper)
    def test_disable_hooks_is_explicit(self):
        config=install.plan(self.args(disable_hooks=True))
        self.assertIn("lefthook-disabled.sh",install.wrapper(config,"ops.py","update"))
    def test_existing_destination_is_not_overwritten(self):
        (self.root/"ops").mkdir()
        with self.assertRaisesRegex(ValueError,"already exists"):
            install.plan(self.args())
    def test_overlap_with_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"overlap"):
            install.plan(self.args(ops_home=self.source/"nested"))
    def test_private_artifact_path_is_rejected(self):
        self.assertTrue(privacy.inspect_path("state/good.json"))
        self.assertTrue(privacy.inspect_path("native/fence.so"))
        self.assertTrue(privacy.inspect_path(".env"))
        self.assertEqual(privacy.inspect_path("examples/operations.env.example"),[])
    def test_scanner_does_not_echo_secret(self):
        secret="sk-"+"A"*30
        issues=privacy.inspect_text("synthetic.txt","key="+secret)
        self.assertTrue(issues)
        self.assertNotIn(secret,"\n".join(issues))
    def test_personal_home_and_token_are_detected(self):
        home="/".join(["","data","data","com.termux","files","home","synthetic"])
        url="http://127.0.0.1/?token="+"x"*32
        self.assertTrue(privacy.inspect_text("fixture",home))
        self.assertTrue(privacy.inspect_text("fixture",url))
    def test_loopback_fixture_is_allowed(self):
        self.assertEqual(privacy.inspect_text("fixture","http://127.0.0.1/?token=fixture"),[])

if __name__=="__main__":
    unittest.main(verbosity=2)
