"""Validation shared by the installer and release builder (stdlib only)."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import struct
import subprocess

FENCE_NAME = "fence-android-arm64.so"
META_NAME = "fence-android-arm64.json"

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def android_host():
    if platform.machine().lower() not in ("aarch64", "arm64") or not Path("/system/bin/linker64").is_file():
        raise ValueError("Prebuilt fence requires Android arm64/bionic; use --fence none on other hosts")
    result = subprocess.run(["/system/bin/getprop", "ro.build.version.sdk"],
                            check=True, text=True, capture_output=True, timeout=10)
    if not result.stdout.strip().isdigit():
        raise ValueError("Cannot determine Android API level")
    return int(result.stdout.strip())

def validate_fence(binary, metadata, source, *, host_api=None):
    binary, metadata, source = map(Path, (binary, metadata, source))
    info = json.loads(metadata.read_text())
    target = info.get("target", {})
    if info.get("format") != 1 or {k:target.get(k) for k in ("os","arch","libc")} != {
            "os":"android","arch":"aarch64","libc":"bionic"}:
        raise ValueError("Unsupported fence metadata target")
    api = target.get("min_api")
    if type(api) is not int or api < 24 or api > 100:
        raise ValueError("Invalid minimum Android API")
    if not re.fullmatch(r"[0-9a-f]{40}", info.get("source_commit", "")):
        raise ValueError("Invalid fence source commit")
    if info.get("source_sha256") != digest(source):
        raise ValueError("Fence source does not match this tools archive")
    if info.get("sha256") != digest(binary):
        raise ValueError("Fence SHA-256 mismatch")
    header = binary.read_bytes()[:64]
    if len(header) != 64 or header[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH",header,16) != (3,183):
        raise ValueError("Fence must be an ELF64 little-endian AArch64 shared object")
    if (android_host() if host_api is None else host_api) < api:
        raise ValueError(f"Fence requires Android API {api} or newer")
    return info

def fence_path(path):
    if any(c.isspace() or c == ":" for c in str(path)):
        raise ValueError("Fence installation path cannot contain whitespace or ':'; choose another --ops-home or --fence none")

def smoke_fence(root, binary):
    env = dict(os.environ, DSH_FENCE_SO=str(Path(binary).resolve()), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([__import__("sys").executable, str(Path(root)/"test_fence.py")],
                   env=env, check=True, timeout=30)
