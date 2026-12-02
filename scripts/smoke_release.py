#!/usr/bin/env python3
"""Validate a downloaded release in temporary directories on Android arm64."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def observe(service):
    if not service:
        return None
    prefix=Path(os.environ["PREFIX"])
    output=subprocess.check_output(["sv","status",str(prefix/"var/service"/service)],text=True)
    match=re.search(r"\(pid (\d+)\)",output)
    if not match:
        raise RuntimeError("Observed service is not running")
    return match[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--assets",type=Path,required=True)
    p.add_argument("--source-repo",type=Path,required=True)
    p.add_argument("--observe-service")
    args=p.parse_args()
    assets=args.assets.resolve()
    records={}
    for line in (assets/"SHA256SUMS").read_text().splitlines():
        match=re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)",line)
        if not match or match[2] in records:
            raise ValueError("Invalid SHA256SUMS")
        records[match[2]]=match[1]
    for name,expected in records.items():
        if hashlib.sha256((assets/name).read_bytes()).hexdigest()!=expected:
            raise ValueError("Checksum mismatch: "+name)
    metadata=json.loads((assets/"fence-android-arm64.json").read_text())
    before=observe(args.observe_service)
    with tempfile.TemporaryDirectory(prefix="dsh-release-smoke-") as temp:
        base=Path(temp);ops=base/"ops";commands=base/"commands";data=base/"data"
        env=dict(os.environ,DSH_INSTALL_ASSET_DIR=str(assets),DSH_RELEASE_VERSION=metadata["version"],
                 PYTHONDONTWRITEBYTECODE="1")
        subprocess.run(["bash",str(assets/"install.sh"),"--source-repo",str(args.source_repo.resolve()),
                        "--ops-home",str(ops),"--bin-dir",str(commands),"--data-home",str(data),
                        "--disable-hooks","--apply"],env=env,check=True,timeout=120)
        for command in ("dsh-preflight","dsh-update"):
            subprocess.run(["bash",str(commands/command),"--help"],check=True,capture_output=True,timeout=20)
        subprocess.run([sys.executable,str(ops/"test_fence.py")],
                       env=dict(env,DSH_FENCE_SO=str(ops/"build/dsh-fence.so")),check=True,timeout=30)
        if data.exists() or (ops/"current").exists() or (ops/"state/good.json").exists():
            raise RuntimeError("Release smoke unexpectedly created deployment state")
        if observe(args.observe_service)!=before:
            raise RuntimeError("Observed service PID changed")
        print("PASS downloaded release: hashes, bootstrap, installed wrappers and installed fence")
        print("PASS no business data, current runtime or last-good state created; observed service unchanged")
        print("Source commit: "+metadata["source_commit"])

if __name__=="__main__":
    main()
