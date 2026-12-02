#!/usr/bin/env python3
"""Read-only host checks; no dependency installation, network, or service mutation."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

TESTED_DSH={"0.2.2-rc.5"}

def pnpm_version(metadata):
    value=metadata.get("packageManager","")
    match=re.fullmatch(r"pnpm@(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)(?:\+sha(?:224|256|384|512)\.[0-9a-fA-F]+)?",value)
    if not match:
        raise ValueError("packageManager must pin an exact pnpm version")
    return match[1]

def installed_pnpm_entry(repo,pin,fallback):
    entry=Path(repo)/"node_modules/pnpm/bin/pnpm.mjs"
    if not entry.is_file():
        return fallback
    version=json.loads((entry.parent.parent/"package.json").read_text()).get("version")
    if version!=pin:
        raise ValueError("Installed workspace pnpm does not match packageManager")
    return entry

def node_preload_option(path):
    # NODE_OPTIONS has its own parser; shell quoting the environment value is insufficient.
    return "--require=" + json.dumps(str(path),ensure_ascii=False)

def probe(argv):
    return subprocess.check_output([str(a) for a in argv],stderr=subprocess.PIPE,text=True,timeout=10).strip()

def inspect_environment(source,prefix):
    source=Path(source);prefix=Path(prefix)
    checks=[]
    def check(name,ok,detail,required=True):
        checks.append({"name":name,"ok":bool(ok),"detail":detail,"required":required})
    check("python",sys.version_info >= (3,12),"Python 3.12+ required")
    try:
        metadata=json.loads((source/"package.json").read_text())
        pin=pnpm_version(metadata)
    except (OSError,ValueError):
        metadata={};pin=None
    check("dsh-layout",bool(pin) and metadata.get("name")=="@deepseek-ai/dsh-root" and
          (source/".git").exists() and (source/"native/system/packages/entry/src/flock.c").is_file(),
          "DSH checkout, flock source and exact pnpm packageManager required")
    check("tested-dsh",metadata.get("version") in TESTED_DSH,
          "Only DSH 0.2.2-rc.5 has full historical deployment evidence; other releases need adaptation",False)
    node={}
    try:
        node=json.loads(probe([prefix/"bin/node","-e",
            "console.log(JSON.stringify({version:process.versions.node,platform:process.platform,arch:process.arch,availableMiB:typeof process.availableMemory==='function'?Math.round(process.availableMemory()/1048576):null}))"]))
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    match=re.match(r"^(\d+)\.(\d+)\.(\d+)",node.get("version",""))
    check("node-version",bool(match) and tuple(map(int,match.groups())) >= (24,9,0),"Node 24.9+ required")
    check("host-platform",node.get("platform")=="android" and node.get("arch")=="arm64",
          "Runtime adapters currently target Android arm64; Linux can run source-only checks")
    check("memory-headroom",node.get("availableMiB") is not None and node["availableMiB"]>=4096,
          "Less than 4096 MiB available to Node, or unavailable measurement; allow extra native/concurrent memory",False)
    for tool in ("bash","git","clang","make","cmake","pkg-config","node-gyp","npm","rg","flock","readlink","sha256sum"):
        found=shutil.which(tool) is not None
        check("tool:"+tool,found,(tool+" available") if found else ("Missing required tool: "+tool))
    check("runit",shutil.which("sv") is not None,"termux-services/runit needed before service activation",False)
    check("node-headers",(prefix/"include/node/node_api.h").is_file(),"Node headers must exist under PREFIX/include/node")
    try:
        vips=probe(["pkg-config","--modversion","vips-cpp"])
    except (OSError,subprocess.SubprocessError):
        vips=None
    check("libvips",bool(vips),"libvips C++ development metadata required; exact minimum depends on sharp")
    entries=[source/"node_modules/pnpm/bin/pnpm.mjs",prefix/"lib/node_modules/pnpm/bin/pnpm.mjs"]
    versions=[]
    for entry in entries:
        if entry.is_file():
            try:
                versions.append(json.loads((entry.parent.parent/"package.json").read_text())["version"])
            except (OSError,ValueError,KeyError):
                pass
    check("pnpm-entry",bool(versions),"Install the exact pnpm version declared by the selected DSH checkout")
    check("pnpm-version",pin in versions,"Installed pnpm differs from checkout pin; automatic manager download may require network",False)
    hook=os.environ.get("DSH_LEFTHOOK_TERMUX_BIN","")
    check("lefthook-choice",bool(hook) and os.access(hook,os.X_OK),
          "Provide executable DSH_LEFTHOOK_TERMUX_BIN or explicitly install with --disable-hooks")
    check("host-maintenance","dsh-fence" not in os.environ.get("LD_PRELOAD",""),
          "Run build/maintenance outside dsh-fence; inherited restrictions are never cleared automatically")
    errors=[c["name"] for c in checks if c["required"] and not c["ok"]]
    warnings=[c["name"] for c in checks if not c["required"] and not c["ok"]]
    return {"schema_version":1,"ready":not errors,"dsh_version":metadata.get("version"),
            "node":node,"pnpm_required":pin,"pnpm_installed":versions,"libvips":vips,
            "checks":checks,"errors":errors,"warnings":warnings}
