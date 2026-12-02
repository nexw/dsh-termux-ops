#!/usr/bin/env python3
"""Source-only checks. --fence builds and tests a fresh temporary binary on Termux."""
import argparse
import ast
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def run(args,env=None):
    subprocess.run([str(x) for x in args],cwd=ROOT,check=True,env=env)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fence",action="store_true")
    args=parser.parse_args()
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
    manifest=__import__("json").loads((ROOT/"source-manifest.json").read_text())["files"]
    for name in manifest:
        path=ROOT/name
        if path.suffix==".py":
            ast.parse(path.read_text(),filename=name)
        if path.suffix in (".mjs",".cjs"):
            run(["node","--check",path],env)
    for name in manifest:
        if name.endswith(".md"):
            for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)",(ROOT/name).read_text()):
                if "://" in target or target.startswith(("#","mailto:")):
                    continue
                destination=(ROOT/name).parent/target.split("#",1)[0]
                if not destination.exists():
                    raise RuntimeError("Broken local documentation link: "+name+" -> "+target)
    shells=[ROOT/name for name in manifest if (ROOT/name).read_text().startswith(("#!/usr/bin/env bash","#!/usr/bin/env sh"))]
    run(["shellcheck","-f","gcc",*shells],env)
    run([sys.executable,ROOT/"scripts/check_publication.py"],env)
    run([sys.executable,ROOT/"test_ops.py"],env)
    run(["node",ROOT/"test-fs.cjs"],env)
    run([sys.executable,ROOT/"test_project.py"],env)
    run([sys.executable,ROOT/"test_readiness.py"],env)
    run([sys.executable,ROOT/"test_distribution.py"],env)
    if args.fence:
        with tempfile.TemporaryDirectory(prefix="dsh-fence-source-check-") as temp:
            binary=Path(temp)/"dsh-fence.so"
            run([sys.executable,ROOT/"scripts/build_fence.py","--output",binary],env)
            run([sys.executable,ROOT/"test_fence.py"],dict(env,DSH_FENCE_SO=str(binary)))
    print("PASS source checks; live DSH deployment was not changed")

if __name__=="__main__":
    main()
