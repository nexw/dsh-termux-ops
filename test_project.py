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

    def test_broken_symlink_destination_is_rejected(self):
        (self.root/"ops").symlink_to(self.root/"missing")
        with self.assertRaisesRegex(ValueError,"already exists"):
            install.plan(self.args())
    def test_wrapper_transmits_prefix_and_tool_path(self):
        prefix=self.root/"alternate prefix";(prefix/"bin").mkdir(parents=True)
        import shutil
        (prefix/"bin/bash").symlink_to(shutil.which("bash"))
        config=install.plan(self.args(prefix=prefix))
        ops=self.root/"ops";ops.mkdir()
        (ops/"marker.sh").write_text('printf "%s\\n%s\\n" "$PREFIX" "$PATH"\n')
        wrapper=self.root/"wrapper.sh";wrapper.write_text(install.wrapper(config,"marker.sh",None))
        result=subprocess.run(["bash",str(wrapper)],check=True,text=True,capture_output=True)
        lines=result.stdout.splitlines()
        self.assertEqual(lines[0],str(prefix))
        self.assertEqual(lines[1].split(":")[0],str(prefix/"bin"))
    def test_complete_disabled_runit_example_is_generated(self):
        install.apply(install.plan(self.args()))
        generated=self.root/"ops/examples/generated-runit"
        self.assertTrue((generated/"down").is_file())
        self.assertTrue((generated/"log/run").is_file())
        self.assertIn("LOGDIR",(generated/"log/run").read_text())
        self.assertEqual((self.root/"ops/installation.json").stat().st_mode & 0o777,0o600)
    def test_failed_command_publication_removes_new_installation(self):
        from unittest.mock import patch
        config=install.plan(self.args())
        real_rename=install.os.rename
        def fail_second(source,destination):
            if Path(destination)==self.root/"commands":
                raise OSError("fixture publication failure")
            return real_rename(source,destination)
        with patch.object(install.os,"rename",side_effect=fail_second):
            with self.assertRaisesRegex(OSError,"publication failure"):
                install.apply(config)
        self.assertFalse((self.root/"ops").exists())
        self.assertFalse((self.root/"commands").exists())
    def test_installed_direct_call_reads_configuration(self):
        from unittest.mock import patch
        import os,types
        config=install.plan(self.args(prefix=self.root/"configured prefix"))
        install.apply(config)
        path=self.root/"ops/ops.py"
        module=types.ModuleType("installed_configuration_fixture");module.__file__=str(path)
        with patch.dict(os.environ,{},clear=True):
            exec(compile(path.read_text(),str(path),"exec"),module.__dict__)
        self.assertEqual(module.STATE,self.root/"private-state")
        self.assertEqual(module.SOURCE,self.source)
        self.assertEqual(module.DATA,self.root/"application-data")
        self.assertEqual(module.PREFIX,self.root/"configured prefix")
        self.assertEqual(module.SERVICE,"fixture-service")
    def test_manifest_parent_symlink_is_not_followed(self):
        from unittest.mock import patch
        fake=self.root/"source-tree";fake.mkdir()
        outside=self.root/"outside";outside.mkdir();(outside/"file.md").write_text("fixture")
        (fake/"docs").symlink_to(outside,target_is_directory=True)
        (fake/"source-manifest.json").write_text(json.dumps({"files":["docs/file.md"]}))
        with patch.object(install,"ROOT",fake):
            with self.assertRaisesRegex(ValueError,"symlinks"):
                install.source_files()

    def history_fixture(self):
        tree=self.root/"history";tree.mkdir()
        commands=[
            ["git","init","--quiet","-b","main",str(tree)],
            ["git","-C",str(tree),"config","user.name","Example Contributor"],
            ["git","-C",str(tree),"config","user.email","contributor@example.invalid"],
        ]
        for argv in commands:
            subprocess.run(argv,check=True)
        (tree/"README.md").write_text("synthetic fixture\\n")
        subprocess.run(["git","-C",str(tree),"add","README.md"],check=True)
        subprocess.run(["git","-C",str(tree),"-c","core.hooksPath=/dev/null","-c","commit.gpgsign=false",
                        "commit","--quiet","-m","Synthetic fixture"],check=True)
        return tree
    def test_public_contributor_identity_does_not_require_history_rewrite(self):
        tree=self.history_fixture()
        count,issues=privacy.scan(tree,history=True)
        self.assertEqual(count,1);self.assertEqual(issues,[])
    def test_anonymous_export_can_request_strict_identity_policy(self):
        tree=self.history_fixture()
        count,issues=privacy.scan(tree,history=True,strict_identity=True)
        self.assertIn("commit-metadata: non-review-identity",issues)


if __name__=="__main__":
    unittest.main(verbosity=2)
