#!/usr/bin/env python3
"""Isolated regression checks. No production service or data is touched."""
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
import http.server
import threading
import os
import datetime as dt
from unittest.mock import patch

class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix="dsh-ops-test-")
        self.root=Path(self.temporary.name)
        source=Path(__file__).with_name("ops.py")
        self.m=types.ModuleType("operations_under_test")
        self.m.__file__=str(source)
        exec(compile(source.read_text(),str(source),"exec"),self.m.__dict__)
        for name in ("OPS","STATE","SOURCE"):
            setattr(self.m,name,self.root/name)
            getattr(self.m,name).mkdir()
        self.m.DATA=self.root/"data-home"
        self.m.LEGACY=self.root/"legacy.json"
        self.m.RUN=self.root/"run";self.m.RUN.mkdir()
        self.a=self.runtime("a","aaa")
        self.b=self.runtime("b","bbb")
        self.c=self.runtime("c","aaa")
        (self.m.OPS/"current").symlink_to(self.a)
    def tearDown(self):
        self.temporary.cleanup()
    def runtime(self,name,commit):
        p=self.root/name;p.mkdir()
        self.m.atomic_json(p/"manifest.json",{"commit":commit,"version":name})
        return p
    def test_health_follows_token_exchange_with_cookie(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/?token=fixture":
                    self.send_response(303)
                    self.send_header("Set-Cookie","session=valid; Path=/")
                    self.send_header("Location","/")
                    self.end_headers()
                elif self.headers.get("Cookie") == "session=valid":
                    self.send_response(200);self.end_headers()
                    self.wfile.write(b"<html><head>"+b" "*20000+b"<title>DeepSeek Harness</title></head></html>")
                else:
                    self.send_response(401);self.end_headers()
            def log_message(self,*args):
                pass
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            try:
                url="http://127.0.0.1:"+str(server.server_port)+"/?token=fixture"
                self.m.authenticated_page(url)
            finally:
                server.shutdown();worker.join()
    def test_optional_plugin_failure_is_reported_for_current_boot(self):
        log=self.root/"var/log/sv"/self.m.SERVICE/"current"
        log.parent.mkdir(parents=True)
        stamp=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d_%H:%M:%S.%f")
        log.write_text(stamp+" import-claude (dsh-chat-import): failed to import: fixture\n")
        with patch.object(self.m,"PREFIX",self.root):
            result=self.m.profile_warnings(os.getpid())
        self.assertEqual(result,[{"entry":"import-claude","package":"dsh-chat-import","status":"failed to import"}])
    def policy_repo(self):
        repo=self.m.SOURCE
        (repo/"pnpm-workspace.yaml").write_text("allowBuilds:\n  esbuild: true\n  lefthook: true\n  node-pty: true\n  koffi: true\n")
        self.m.atomic_json(repo/"package.json",{"name":"fixture","scripts":{}})
        return repo
    def test_unreviewed_dependency_script_is_blocked(self):
        repo=self.policy_repo()
        package=repo/"node_modules/.pnpm/unreviewed@1/node_modules/unreviewed"
        package.mkdir(parents=True)
        self.m.atomic_json(package/"package.json",{"name":"unreviewed","scripts":{"install":"run-unreviewed"}})
        with self.assertRaisesRegex(RuntimeError,"not reviewed"):
            self.m.dependency_build_policy(repo)
    def test_new_enabled_build_requires_review(self):
        repo=self.policy_repo()
        with (repo/"pnpm-workspace.yaml").open("a") as stream:
            stream.write("  newly-enabled: true\n")
        with self.assertRaisesRegex(RuntimeError,"New enabled"):
            self.m.dependency_build_policy(repo)
    def test_stuck_command_times_out(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.m.execute([sys.executable,"-c","import time;time.sleep(30)"],timeout=0.1)
    def test_rebuild_preserves_previous_distinct_commit(self):
        self.m.atomic_json(self.m.STATE/"good.json",{"previous_runtime":str(self.b),"previous_ref":"bbb","snapshot_run":"old"})
        self.m.record_good(self.c,self.a,"new-snapshot",self.m.RUN)
        good=self.m.read_json(self.m.STATE/"good.json")
        self.assertEqual(good["previous_runtime"],str(self.b))
        self.assertEqual(good["snapshot_run"],"old")
        self.assertEqual(good["current_runtime"],str(self.c))
    def test_first_same_commit_migration_retains_validated_baseline(self):
        self.m.record_good(self.c,self.a,"snapshot",self.m.RUN)
        good=self.m.read_json(self.m.STATE/"good.json")
        self.assertEqual(good["previous_runtime"],str(self.a))
        self.assertEqual(good["data_snapshot"],"snapshot")
    def test_different_commit_records_previous(self):
        self.m.record_good(self.b,self.a,"snapshot",self.m.RUN)
        good=self.m.read_json(self.m.STATE/"good.json")
        self.assertEqual(good["previous_runtime"],str(self.a))
        self.assertEqual(good["data_snapshot"],"snapshot")
    def test_snapshot_restore_preserves_new_data_and_symlinks(self):
        self.m.DATA.mkdir()
        (self.m.DATA/"content").write_text("old")
        (self.m.DATA/"link").symlink_to(self.root/"external")
        snapshot=self.m.snapshot_data()
        (self.m.DATA/"content").write_text("new")
        self.m.restore_data(snapshot,self.m.RUN)
        self.assertEqual((self.m.DATA/"content").read_text(),"old")
        self.assertTrue((self.m.DATA/"link").is_symlink())
        preserved=list(self.root.glob("data-home.before-restore-*"))
        self.assertEqual(len(preserved),1)
        self.assertEqual((preserved[0]/"content").read_text(),"new")
    def test_second_process_cannot_take_update_lock(self):
        with self.m.update_lock():
            code="import fcntl,sys; f=open(sys.argv[1],'a+'); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)"
            result=subprocess.run([sys.executable,"-c",code,str(self.m.OPS/"locks/update.lock")],capture_output=True)
            self.assertNotEqual(result.returncode,0)
        with self.m.update_lock():
            pass
    def test_failed_activation_restores_pointer_and_data(self):
        calls=[]
        health=[RuntimeError("candidate not healthy"),123]
        def check(runtime,timeout):
            outcome=health.pop(0)
            if isinstance(outcome,Exception):raise outcome
            return outcome
        with patch.multiple(self.m,service_pid=lambda:123,service_down=lambda:calls.append("down"),service_up=lambda:calls.append("up"),
                            snapshot_data=lambda:"snapshot",restore_data=lambda *args:calls.append("restore"),healthy=check):
            with self.assertRaisesRegex(RuntimeError,"candidate not healthy"):
                self.m.activate(self.b)
        self.assertEqual(self.m.current_runtime(),self.a)
        self.assertIn("restore",calls)
        self.assertFalse((self.m.STATE/"good.json").exists())
    def test_failed_snapshot_restores_service_without_switching(self):
        calls=[]
        def fail():raise OSError("no space")
        with patch.multiple(self.m,service_pid=lambda:123,service_down=lambda:calls.append("down"),service_up=lambda:calls.append("up"),
                            snapshot_data=fail,healthy=lambda *args:123):
            with self.assertRaises(OSError):
                self.m.activate(self.b)
        self.assertEqual(self.m.current_runtime(),self.a)
        self.assertEqual(calls,["down","up"])
    def test_interrupt_during_switch_recovers(self):
        calls=[]
        def interrupted(*args):raise KeyboardInterrupt()
        health_calls=0
        def check(*args):
            nonlocal health_calls
            health_calls+=1
            if health_calls==1:raise KeyboardInterrupt()
            return 123
        with patch.multiple(self.m,service_pid=lambda:123,service_down=lambda:None,service_up=lambda:None,
                            snapshot_data=lambda:"snapshot",restore_data=lambda *a:calls.append("restore"),healthy=check):
            with self.assertRaises(KeyboardInterrupt):
                self.m.activate(self.b)
        self.assertEqual(self.m.current_runtime(),self.a)
        self.assertEqual(calls,["restore"])
    def test_failed_build_does_not_activate(self):
        def fail(runtime):raise RuntimeError("compiler failed")
        args=types.SimpleNamespace(adopt_current=False,offline=True,ref="release")
        with patch.multiple(self.m,resolve_target=lambda *args:"ccc",execute=lambda *a,**k:None,install_and_build=fail,activate=lambda *a:self.fail("activated failed build")):
            with self.assertRaisesRegex(RuntimeError,"compiler failed"):
                self.m.update(args)
        self.assertEqual(self.m.current_runtime(),self.a)

if __name__=="__main__":
    unittest.main(verbosity=2)
