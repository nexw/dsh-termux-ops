#!/usr/bin/env bash
# Pinned bootstrap: verifies release assets before extracting or executing them.
set -euo pipefail
command -v python3 >/dev/null || { echo 'Install Python first: pkg install python' >&2; exit 1; }
command -v curl >/dev/null || { echo 'Install curl first: pkg install curl' >&2; exit 1; }
python3 - "$@" <<'PY'
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import tempfile

VERSION = "v0.1.0"
repo = os.environ.get("DSH_RELEASE_REPO", "nexw/dsh-termux-ops")
version = os.environ.get("DSH_RELEASE_VERSION", VERSION)
if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?", version):
    sys.exit("Invalid release repository or version")
args = sys.argv[1:]
mode = "prebuilt"
# Strip bootstrap-only --fence so Python receives exactly one explicit value.
forward = []
i = 0
while i < len(args):
    value = args[i]
    if value == "--fence":
        i += 1
        if i == len(args):
            sys.exit("--fence requires prebuilt, source or none")
        mode = args[i]
    elif value.startswith("--fence="):
        mode = value.split("=", 1)[1]
    elif value.startswith(("--fence-binary", "--fence-metadata")):
        sys.exit("Local binary overrides are unavailable in the release bootstrap")
    else:
        forward.append(value)
    i += 1
if mode not in ("prebuilt", "source", "none"):
    sys.exit("--fence requires prebuilt, source or none")
if "--help" in forward or "-h" in forward:
    print("Release installer: [--fence prebuilt|source|none] --source-repo PATH [--apply]")
    print("Other options: --ops-home, --bin-dir, --data-home, --state-home, --prefix, --service, --disable-hooks")
    print("Default: preview only; prebuilt fence. No service is started.")
    sys.exit(0)
names = [f"dsh-termux-ops-{version}.tar.gz"]
if mode == "prebuilt":
    names += ["fence-android-arm64.so", "fence-android-arm64.json"]
fixture = os.environ.get("DSH_INSTALL_ASSET_DIR")
with tempfile.TemporaryDirectory(prefix="dsh-release-install-") as temp:
    work = Path(temp)
    def fetch(name):
        destination = work/name
        if fixture:
            import shutil
            shutil.copyfile(Path(fixture)/name, destination)
        else:
            url = f"https://github.com/{repo}/releases/download/{version}/{name}"
            subprocess.run(["curl","--fail","--show-error","--silent","--location",
                            "--proto","=https","--proto-redir","=https","--connect-timeout","20",
                            "--max-time","180","--retry","2",url,"-o",str(destination)],check=True)
        return destination
    sums = {}
    for line in fetch("SHA256SUMS").read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        if not match or match[2] in sums:
            sys.exit("Invalid SHA256SUMS")
        sums[match[2]] = match[1]
    for name in names:
        asset = fetch(name)
        if hashlib.sha256(asset.read_bytes()).hexdigest() != sums.get(name):
            sys.exit("SHA-256 mismatch: " + name)
    source = work/"source"
    source.mkdir(mode=0o700)
    with tarfile.open(work/names[0], "r:gz") as archive:
        members = archive.getmembers()
        if len(members) > 500 or sum(m.size for m in members) > 16*1024*1024:
            sys.exit("Unexpected source archive size")
        seen = set()
        for member in members:
            path = PurePosixPath(member.name)
            if (not member.isfile() or path.is_absolute() or ".." in path.parts
                    or str(path) != member.name or member.name in seen):
                sys.exit("Unsafe source archive member")
            seen.add(member.name)
        archive.extractall(source, members=members, filter="data")
    release = json.loads((source/"release.json").read_text())
    if release.get("version") != version:
        sys.exit("Tools archive version mismatch")
    if mode == "prebuilt":
        metadata = json.loads((work/"fence-android-arm64.json").read_text())
        if metadata.get("source_commit") != release.get("source_commit") or metadata.get("version") != version:
            sys.exit("Tools and fence release mismatch")
    command = [sys.executable, str(source/"install.py"), "--fence", mode]
    if mode == "prebuilt":
        command += ["--fence-binary", str(work/"fence-android-arm64.so"),
                    "--fence-metadata", str(work/"fence-android-arm64.json")]
    subprocess.run(command + forward, check=True, env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"))
PY
