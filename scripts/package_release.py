#!/usr/bin/env python3
"""Build a release from a clean Git commit. CI uses a pinned Android NDK compiler."""
import argparse
import gzip
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from distribution import FENCE_NAME, META_NAME, digest, validate_fence
from scripts.build_fence import build
from install import source_files

ROOT=Path(__file__).resolve().parents[1]

def git(*args):
    return subprocess.check_output(["git","-C",str(ROOT),*args],text=True).strip()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version",required=True)
    p.add_argument("--output",type=Path,default=ROOT/"dist")
    args=p.parse_args()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?",args.version):
        p.error("Invalid release version")
    if git("status","--porcelain"):
        p.error("Commit all source changes before packaging")
    commit=git("rev-parse","HEAD")
    epoch=int(git("show","-s","--format=%ct","HEAD"))
    output=args.output.resolve()
    if output.exists() and any(output.iterdir()):
        p.error("Output directory must be empty")
    output.mkdir(parents=True,exist_ok=True)
    compiler=shlex.split(os.environ.get("CC","clang"))
    macros=subprocess.check_output(compiler+["-dM","-E","-x","c","-"],input="",text=True)
    match=re.search(r"^#define __ANDROID_MIN_SDK_VERSION__ (\d+)$",macros,re.M)
    if not match:
        match=re.search(r"^#define __ANDROID_API__ (\d+)$",macros,re.M)
    if not match or "__aarch64__" not in macros or "__ANDROID__" not in macros:
        p.error("Use an Android arm64 compiler with an explicit API target")
    api=int(match[1])
    binary=build(output/FENCE_NAME)
    info={
        "format":1,"version":args.version,"source_commit":commit,
        "source_sha256":digest(ROOT/"native/fence/dsh-fence.c"),"sha256":digest(binary),
        "target":{"os":"android","arch":"aarch64","libc":"bionic","min_api":api},
        "compiler":subprocess.check_output(compiler+["--version"],text=True).splitlines()[0],
        "validation":"ELF/header/hash checked at build; installer runs basic smoke on the target device",
    }
    metadata=output/META_NAME
    metadata.write_text(json.dumps(info,indent=2)+"\n")
    validate_fence(binary,metadata,ROOT/"native/fence/dsh-fence.c",host_api=api)
    release={"format":1,"version":args.version,"source_commit":commit}
    manifest=source_files()
    # The archive intentionally has no top-level directory, private state or binaries.
    with (output/f"dsh-termux-ops-{args.version}.tar.gz").open("wb") as raw:
        with gzip.GzipFile(filename="",mode="wb",fileobj=raw,mtime=epoch) as compressed:
            with tarfile.open(fileobj=compressed,mode="w",format=tarfile.PAX_FORMAT) as archive:
                for name in sorted(manifest+["release.json"]):
                    content=(json.dumps(release,indent=2)+"\n").encode() if name=="release.json" else (ROOT/name).read_bytes()
                    entry=tarfile.TarInfo(name);entry.size=len(content);entry.mtime=epoch
                    entry.mode=0o755 if name.endswith((".sh",".py")) or name.startswith("bin/") else 0o644
                    archive.addfile(entry,io.BytesIO(content))
    (output/"install.sh").write_bytes((ROOT/"install.sh").read_bytes())
    names=sorted(p.name for p in output.iterdir())
    (output/"SHA256SUMS").write_text("".join(f"{digest(output/name)}  {name}\n" for name in names))
    print(json.dumps(release))
    print("Created source archive, Android fence, metadata, bootstrap and SHA256SUMS")

if __name__=="__main__":
    main()
