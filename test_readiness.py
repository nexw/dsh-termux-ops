#!/usr/bin/env python3
"""Readiness and first-preparation checks, isolated from host operations."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import preflight
import test_ops

class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="preflight-fixture-")
        self.root=Path(self.temp.name);self.source=self.root/"source";self.prefix=self.root/"prefix"
        self.source.mkdir();(self.source/".git").mkdir()
        self.metadata={"name":"@deepseek-ai/dsh-root","version":"0.2.2-rc.5","packageManager":"pnpm@11.28.5"}
        (self.source/"package.json").write_text(json.dumps(self.metadata))
        for path in ("native/system/packages/entry/src/flock.c",):
            p=self.source/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("fixture")
        for path in ("bin/node","bin/hook","include/node/node_api.h","lib/node_modules/pnpm/bin/pnpm.mjs"):
            p=self.prefix/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("fixture");p.chmod(0o700)
        (self.prefix/"lib/node_modules/pnpm/package.json").write_text(json.dumps({"version":"11.28.5"}))
    def tearDown(self):
        self.temp.cleanup()
    def report(self,platform="android",version="26.3.1",memory=6000):
        def fake_probe(argv):
            if str(argv[0]).endswith("/node"):
                return json.dumps({"platform":platform,"arch":"arm64","version":version,"availableMiB":memory})
            return "8.18.7"
        with patch.object(preflight,"probe",side_effect=fake_probe), \
             patch.object(preflight.shutil,"which",return_value="/synthetic/tool"), \
             patch.dict(os.environ,{"DSH_LEFTHOOK_TERMUX_BIN":str(self.prefix/"bin/hook")},clear=True):
            return preflight.inspect_environment(self.source,self.prefix)
    def test_supported_fixture_is_ready_without_writes(self):
        before=sorted(self.root.rglob("*"));report=self.report()
        self.assertTrue(report["ready"],report)
        self.assertEqual(before,sorted(self.root.rglob("*")))
    def test_linux_is_not_claimed_as_runtime_supported(self):
        self.assertIn("host-platform",self.report(platform="linux")["errors"])
    def test_old_node_is_rejected(self):
        self.assertIn("node-version",self.report(version="24.8.0")["errors"])
    def test_low_memory_warns_without_inventing_capacity(self):
        report=self.report(memory=2048)
        self.assertTrue(report["ready"]);self.assertIn("memory-headroom",report["warnings"])
    def test_unknown_dsh_is_reported_as_untested(self):
        self.metadata["version"]="0.2.3-fixture"
        (self.source/"package.json").write_text(json.dumps(self.metadata))
        self.assertIn("tested-dsh",self.report()["warnings"])
    def test_node_options_support_spaces_quotes_and_unicode(self):
        module=self.root/"preload quoted path 中文's.cjs"
        module.write_text("globalThis.preloadFixture = true")
        env=dict(os.environ,NODE_OPTIONS=preflight.node_preload_option(module))
        import subprocess
        result=subprocess.run(["node","-p","globalThis.preloadFixture === true"],env=env,
                              check=True,capture_output=True,text=True)
        self.assertEqual(result.stdout.strip(),"true")
    def test_postinstall_uses_workspace_pinned_manager(self):
        entry=self.source/"node_modules/pnpm/bin/pnpm.mjs"
        entry.parent.mkdir(parents=True);entry.write_text("fixture")
        (entry.parent.parent/"package.json").write_text(json.dumps({"version":"11.28.5"}))
        self.assertEqual(preflight.installed_pnpm_entry(self.source,"11.28.5",Path("bootstrap")),entry)
    def test_postinstall_refuses_mismatched_workspace_manager(self):
        entry=self.source/"node_modules/pnpm/bin/pnpm.mjs"
        entry.parent.mkdir(parents=True);entry.write_text("fixture")
        (entry.parent.parent/"package.json").write_text(json.dumps({"version":"0.0.0"}))
        with self.assertRaisesRegex(ValueError,"does not match"):
            preflight.installed_pnpm_entry(self.source,"11.28.5",Path("bootstrap"))
    def test_exact_manager_integrity_suffix_is_supported(self):
        pin={"packageManager":"pnpm@11.28.5+sha512."+"a"*128}
        self.assertEqual(preflight.pnpm_version(pin),"11.28.5")
    def test_floating_or_different_manager_is_rejected(self):
        for value in ("pnpm@latest","npm@11.0.0","pnpm@^11"):
            with self.assertRaises(ValueError):
                preflight.pnpm_version({"packageManager":value})

class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_ops.OperationsTests();self.fixture.setUp()
        self.m=self.fixture.m
    def tearDown(self):
        self.fixture.tearDown()
    def test_first_select_sets_only_pointer(self):
        (self.m.OPS/"current").unlink()
        args=argparse.Namespace(ref="fixture",offline=True,select=True)
        with patch.multiple(self.m,prepare_candidate=lambda args:self.fixture.b,
                            service_up=lambda:self.fail("must not start service"),snapshot_data=lambda:self.fail("must not snapshot business data")):
            self.m.prepare(args)
        self.assertEqual(self.m.current_runtime(),self.fixture.b)
        self.assertFalse((self.m.STATE/"good.json").exists())
        self.assertFalse(self.m.DATA.exists())
    def test_select_does_not_replace_existing_current(self):
        with patch.object(self.m,"prepare_candidate",side_effect=AssertionError("must not prepare")):
            with self.assertRaisesRegex(RuntimeError,"current already exists"):
                self.m.prepare(argparse.Namespace(select=True))
        self.assertEqual(self.m.current_runtime(),self.fixture.a)
    def test_prepare_without_select_keeps_current(self):
        with patch.object(self.m,"prepare_candidate",return_value=self.fixture.b):
            self.m.prepare(argparse.Namespace(select=False))
        self.assertEqual(self.m.current_runtime(),self.fixture.a)
    def test_first_default_target_excludes_alpha(self):
        (self.m.OPS/"current").unlink()
        seen=[]
        def capture(argv,cwd=None,env=None):
            if argv[1]=="tag":
                return "dsh-v0.2.1\ndsh-v0.2.2-rc.5\ndsh-v0.2.3-alpha.1"
            seen.append(argv[-1]);return "fixture-commit"
        with patch.object(self.m,"capture",side_effect=capture):
            self.assertEqual(self.m.resolve_target(None,True),"fixture-commit")
        self.assertEqual(seen,["refs/tags/dsh-v0.2.2-rc.5^{commit}"])
    def test_prerequisite_failure_prevents_dependency_execution(self):
        with patch.multiple(self.m,inspect_environment=lambda *a:{"ready":False,"errors":["fixture-missing"]},
                            execute=lambda *a,**k:self.fail("must not install")):
            with self.assertRaisesRegex(RuntimeError,"prerequisites"):
                self.m.install_and_build(self.fixture.b)

if __name__=="__main__":
    unittest.main(verbosity=2)
