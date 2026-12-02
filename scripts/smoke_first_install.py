#!/usr/bin/env python3
"""Explicit, temporary first-install rehearsal. May populate package-manager caches; never controls services."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def capture(argv,cwd=None):
    return subprocess.check_output([str(x) for x in argv],cwd=cwd,text=True).strip()

def observe(service):
    if not service:
        return None
    text=capture(["sv","status",service])
    match=re.search(r"^run:.*?\(pid (\d+)\)",text)
    return match[1] if match else None

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-repo",type=Path,required=True)
    parser.add_argument("--ref",default="dsh-v0.2.2-rc.5")
    parser.add_argument("--observe-service",help="Optional read-only PID observation; never starts/stops this service")
    parser.add_argument("--run",action="store_true")
    args=parser.parse_args()
    source=args.source_repo.expanduser().resolve()
    if not args.run:
        print("PLAN: local shared clone, temporary install, preflight, full prepare --select, probes and cleanup")
        print("Add --run explicitly. DSH data/services are untouched; dependency caches may be populated.")
        return
    before=observe(args.observe_service)
    worktrees=capture(["git","worktree","list","--porcelain"],source)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(prefix="dsh-first-install-") as temporary:
        parent=Path(temporary);clone=parent/"source checkout";ops=parent/"ops 中文 candidate"
        state=parent/"private state";commands=parent/"command bin";data=parent/"business data"
        subprocess.run(["git","-c","core.hooksPath=/dev/null","clone","--quiet","--shared","--no-checkout",str(source),str(clone)],check=True)
        target=capture(["git","rev-parse","--verify","--end-of-options",args.ref+"^{commit}"],clone)
        subprocess.run(["git","-c","core.hooksPath=/dev/null","checkout","--quiet","--detach",target],cwd=clone,check=True)
        subprocess.run([sys.executable,str(ROOT/"install.py"),"--source-repo",str(clone),
                        "--ops-home",str(ops),"--state-home",str(state),"--bin-dir",str(commands),
                        "--data-home",str(data),"--service","dsh-first-install-test","--disable-hooks","--apply"],
                       env=env,check=True)
        subprocess.run([str(commands/"dsh-preflight")],env=env,check=True)
        subprocess.run([str(commands/"dsh-prepare"),args.ref,"--offline","--select"],env=env,check=True)
        assert (ops/"current/probe.json").is_file()
        assert not (state/"good.json").exists()
        assert not data.exists()
        assert observe(args.observe_service)==before
        assert capture(["git","worktree","list","--porcelain"],source)==worktrees
        print("PASS fresh clone/install/full prepare in spaced Unicode paths; probes passed")
        print("PASS business data, last-good and observed service unchanged; original worktree registry unchanged")

if __name__=="__main__":
    main()
