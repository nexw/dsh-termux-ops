#!/usr/bin/env python3
"""Compile the local fence source to a specified artifact. Never installs it."""
from pathlib import Path
import argparse
import os
import shlex
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def build(output):
    if "dsh-fence" in os.environ.get("LD_PRELOAD",""):
        raise RuntimeError("Build from host maintenance outside dsh-fence")
    output=Path(output).expanduser().resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fence-build-",dir=output.parent) as temp:
        artifact=Path(temp)/"dsh-fence.so"
        command=shlex.split(os.environ.get("CC","clang"))
        command += ["-shared","-fPIC","-O2","-Wall","-Wextra","-Wl,-z,relro,-z,now", "-Wl,-z,max-page-size=16384",
                    "-ffile-prefix-map="+str(ROOT)+"=.",
                    str(ROOT/"native/fence/dsh-fence.c"),"-o",str(artifact),"-ldl"]
        subprocess.run(command,check=True)
        os.replace(artifact,output)
    return output

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=ROOT/"build/dsh-fence.so")
    print(build(p.parse_args().output))
