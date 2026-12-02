#!/usr/bin/env python3
"""Plan a separate installation; --apply copies only the source manifest. Never enables a service."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
COMMANDS = {
    "dsh-update": ("ops.py", "update"), "dsh-rollback": ("ops.py", "rollback"),
    "dsh-doctor": ("ops.py", "doctor"), "dsh-web-url": ("ops.py", "url"),
    "dsh-run": ("launch.sh", None), "dsh-web-official-build": ("build.sh", None),
    "dsh-fence-runner.sh": ("fence-runner.sh", None),
}

def nested(a, b):
    return a == b or a in b.parents or b in a.parents

def source_files():
    names = json.loads((ROOT / "source-manifest.json").read_text())["files"]
    for name in names:
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or (ROOT / path).is_symlink():
            raise ValueError("Unsafe source-manifest entry")
        if not (ROOT / path).is_file():
            raise ValueError("Missing manifest entry: " + name)
    return names

def plan(args):
    source = args.source_repo.expanduser().resolve()
    ops = args.ops_home.expanduser().resolve()
    state = (args.state_home or ops / "state").expanduser().resolve()
    bindir = (args.bin_dir or Path.home() / ".local/bin/dsh-termux-ops").expanduser().resolve()
    data = args.data_home.expanduser().resolve()
    if not (source / "package.json").is_file() or not (source / ".git").exists():
        raise ValueError("source-repo must be a Git DSH checkout")
    if ops.exists() or ops.is_symlink():
        raise ValueError("ops-home already exists; choose a new isolated directory")
    if bindir.exists() or bindir.is_symlink():
        raise ValueError("bin-dir already exists; choose a new isolated directory")
    for left,right in ((ROOT,ops),(ROOT,bindir),(ROOT,state),(source,ops),(source,bindir),(source,state),(ops,bindir),(data,ops),(data,state),(data,bindir)):
        if nested(left,right):
            raise ValueError("Source, installation, commands and data paths must not overlap")
    return {"source_repo":str(source),"ops_home":str(ops),"state_home":str(state),
            "bin_dir":str(bindir),"data_home":str(data),"service":args.service,
            "prefix":str(args.prefix.expanduser().resolve()),"disable_hooks":args.disable_hooks}

def wrapper(config, script, verb):
    ops=Path(config["ops_home"])
    prefix=Path(config["prefix"])
    values={"DSH_OPS_HOME":config["ops_home"],"DSH_OPS_STATE":config["state_home"],
            "DSH_SOURCE_REPO":config["source_repo"],"DSH_HOME":config["data_home"],
            "DSH_WEB_SVC":config["service"]}
    if config["disable_hooks"]:
        values["DSH_LEFTHOOK_TERMUX_BIN"]=str(ops/"compat/build/lefthook-disabled.sh")
    lines=["#!"+str(prefix/"bin/bash"),"set -euo pipefail"]
    lines += ["export "+key+"="+shlex.quote(value) for key,value in values.items()]
    interpreter=sys.executable if script.endswith(".py") else str(prefix/"bin/bash")
    argv=[interpreter,str(ops/script)]
    if verb:
        argv.append(verb)
    lines.append("exec "+" ".join(map(shlex.quote,argv))+' "$@"')
    return "\n".join(lines)+"\n"

def apply(config):
    names=source_files()
    ops=Path(config["ops_home"]); bindir=Path(config["bin_dir"])
    ops.parent.mkdir(parents=True,exist_ok=True)
    bindir.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".dsh-ops-install-",dir=ops.parent) as staging:
        stage=Path(staging)/"ops";stage.mkdir(mode=0o700)
        for name in names:
            target=stage/name
            target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            shutil.copyfile(ROOT/name,target)
            executable=name.endswith((".sh",".py")) or name.startswith(("bin/","compat/wrappers/")) or name.endswith("/run")
            target.chmod(0o700 if executable else 0o600)
        generated=stage/"examples/generated-runit";generated.mkdir(parents=True,mode=0o700)
        service_run="#!"+str(Path(config["prefix"])/"bin/sh")+'\nexec 2>&1\nexec '+shlex.quote(str(bindir/"dsh-run"))+' web --no-open\n'
        (generated/"run").write_text(service_run);(generated/"run").chmod(0o700)
        (stage/"installation.json").write_text(json.dumps(config,indent=2)+"\n")
        os.rename(stage,ops)
    with tempfile.TemporaryDirectory(prefix=".dsh-ops-bin-",dir=bindir.parent) as staging:
        stage=Path(staging)/"bin";stage.mkdir(mode=0o700)
        for command,(script,verb) in COMMANDS.items():
            path=stage/command;path.write_text(wrapper(config,script,verb));path.chmod(0o700)
        os.rename(stage,bindir)
    print("Installed source and wrappers. No service was enabled or restarted.")
    print("Review the generated runit example and follow docs/OPERATIONS.md.")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-repo",type=Path,required=True)
    parser.add_argument("--ops-home",type=Path,default=Path.home()/".local/share/dsh-termux-ops")
    parser.add_argument("--state-home",type=Path)
    parser.add_argument("--bin-dir",type=Path)
    parser.add_argument("--data-home",type=Path,default=Path.home()/".dsh")
    parser.add_argument("--service",default="dsh-web")
    parser.add_argument("--prefix",type=Path,default=Path(os.environ.get("PREFIX","/data/data/com.termux/files/usr")))
    parser.add_argument("--disable-hooks",action="store_true")
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    if not args.service or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in args.service):
        parser.error("service must be a simple service name")
    config=plan(args)
    if args.apply:
        apply(config)
    else:
        print(json.dumps({"mode":"plan-only","configuration":config,"commands":list(COMMANDS),"service_changes":False},indent=2))

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError) as error:
        print("install:",error,file=sys.stderr)
        sys.exit(1)
