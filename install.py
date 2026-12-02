#!/usr/bin/env python3
"""Preview an isolated installation; --apply never enables or restarts a service."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile
from distribution import android_host, fence_path, smoke_fence, validate_fence

ROOT=Path(__file__).resolve().parent
COMMANDS={
    "dsh-update":("ops.py","update"), "dsh-prepare":("ops.py","prepare"),
    "dsh-preflight":("ops.py","preflight"), "dsh-rollback":("ops.py","rollback"),
    "dsh-doctor":("ops.py","doctor"), "dsh-web-url":("ops.py","url"),
    "dsh-run":("launch.sh",None), "dsh-web-official-build":("build.sh",None),
    "dsh-fence-runner.sh":("fence-runner.sh",None),
}

def nested(a,b):
    return a==b or a in b.parents or b in a.parents

def source_files():
    names=json.loads((ROOT/"source-manifest.json").read_text())["files"]
    if len(names)!=len(set(names)):
        raise ValueError("Duplicate source-manifest entry")
    for name in names:
        path=Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Unsafe source-manifest entry")
        if any((ROOT/Path(*path.parts[:i])).is_symlink() for i in range(1,len(path.parts)+1)):
            raise ValueError("Source manifest cannot include symlinks")
        if not (ROOT/path).is_file():
            raise ValueError("Missing manifest entry: "+name)
    return names

def plan(args):
    raw_ops=args.ops_home.expanduser().absolute()
    raw_bin=(args.bin_dir or Path.home()/".local/bin/dsh-termux-ops").expanduser().absolute()
    for path in (raw_ops,raw_bin):
        if os.path.lexists(path):
            raise ValueError("Destination already exists; choose a new isolated directory")
    source=args.source_repo.expanduser().resolve()
    ops=raw_ops.resolve();bindir=raw_bin.resolve()
    state=(args.state_home or ops/"state").expanduser().resolve()
    data=args.data_home.expanduser().resolve()
    if not (source/"package.json").is_file() or not (source/".git").exists():
        raise ValueError("source-repo must be a Git DSH checkout")
    if not args.service or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in args.service):
        raise ValueError("service must be a simple service name")
    pairs=((ROOT,ops),(ROOT,bindir),(ROOT,state),(source,ops),(source,bindir),(source,state),
           (ops,bindir),(state,bindir),(data,ops),(data,state),(data,bindir),(data,source),(data,ROOT))
    if any(nested(a,b) for a,b in pairs) or state==ops:
        raise ValueError("Source, installation, commands and data paths must not overlap")
    fence=getattr(args,"fence","none")
    if fence != "none":
        fence_path(ops)
        android_host()
    binary=getattr(args,"fence_binary",None);metadata=getattr(args,"fence_metadata",None)
    if fence == "prebuilt":
        if not binary or not metadata:
            raise ValueError("--fence prebuilt requires --fence-binary and --fence-metadata")
        validate_fence(binary,metadata,ROOT/"native/fence/dsh-fence.c")
    elif binary or metadata:
        raise ValueError("Binary inputs require --fence prebuilt")
    return {"source_repo":str(source),"ops_home":str(ops),"state_home":str(state),
            "bin_dir":str(bindir),"data_home":str(data),"service":args.service,
            "prefix":str(args.prefix.expanduser().resolve()),"disable_hooks":args.disable_hooks,"fence":fence}

def wrapper(config,script,verb):
    ops=Path(config["ops_home"]);prefix=Path(config["prefix"])
    values={"PREFIX":str(prefix),"DSH_OPS_HOME":str(ops),"DSH_OPS_STATE":config["state_home"],
            "DSH_SOURCE_REPO":config["source_repo"],"DSH_HOME":config["data_home"],"DSH_WEB_SVC":config["service"]}
    if config["disable_hooks"]:
        values["DSH_LEFTHOOK_TERMUX_BIN"]=str(ops/"compat/build/lefthook-disabled.sh")
    lines=["#!"+str(prefix/"bin/bash"),"set -euo pipefail"]
    lines += ["export "+k+"="+shlex.quote(v) for k,v in values.items()]
    lines.append("export PATH="+shlex.quote(str(prefix/"bin"))+':"$PATH"')
    argv=[sys.executable if script.endswith(".py") else str(prefix/"bin/bash"),str(ops/script)]
    if verb:
        argv.append(verb)
    lines.append("exec "+" ".join(map(shlex.quote,argv))+' "$@"')
    return "\n".join(lines)+"\n"

def apply(config, fence_binary=None, fence_metadata=None):
    names=source_files()
    ops=Path(config["ops_home"]);bindir=Path(config["bin_dir"])
    for path in (ops,bindir):
        if os.path.lexists(path):
            raise ValueError("Destination appeared after planning; refusing to overwrite")
    ops.parent.mkdir(parents=True,exist_ok=True)
    bindir.parent.mkdir(parents=True,exist_ok=True)
    installed_identity=None
    with tempfile.TemporaryDirectory(prefix=".dsh-ops-install-",dir=ops.parent) as ops_temp, \
         tempfile.TemporaryDirectory(prefix=".dsh-ops-bin-",dir=bindir.parent) as bin_temp:
        stage=Path(ops_temp)/"ops";stage.mkdir(mode=0o700)
        for name in names:
            target=stage/name;target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            shutil.copyfile(ROOT/name,target)
            executable=name.endswith((".sh",".py")) or name.startswith(("bin/","compat/wrappers/")) or name.endswith("/run")
            target.chmod(0o700 if executable else 0o600)
        mode=config.get("fence","none")
        if mode != "none":
            fence_dir=stage/"build";fence_dir.mkdir(mode=0o700)
            binary=fence_dir/"dsh-fence.so"
            if mode == "prebuilt":
                metadata=fence_dir/"dsh-fence.json"
                shutil.copyfile(fence_binary,binary)
                shutil.copyfile(fence_metadata,metadata)
                validate_fence(binary,metadata,stage/"native/fence/dsh-fence.c")
            elif mode == "source":
                from scripts.build_fence import build
                build(binary)
            else:
                raise ValueError("Unsupported fence mode")
            binary.chmod(0o600)
            smoke_fence(stage,binary)
        generated=stage/"examples/generated-runit"
        (generated/"log").mkdir(parents=True,mode=0o700)
        prefix=Path(config["prefix"])
        run="#!"+str(prefix/"bin/sh")+'\nexec 2>&1\nexec '+shlex.quote(str(bindir/"dsh-run"))+' web --no-open\n'
        log_run="#!"+str(prefix/"bin/sh")+"\nexport LOGDIR="+shlex.quote(str(prefix/"var/log"))+"\nexec "+shlex.quote(str(prefix/"share/termux-services/svlogger"))+' "$@"\n'
        for path,text in ((generated/"run",run),(generated/"log/run",log_run)):
            path.write_text(text);path.chmod(0o700)
        (generated/"down").touch(mode=0o600)
        config_file=stage/"installation.json"
        config_file.write_text(json.dumps(config,indent=2)+"\n");config_file.chmod(0o600)
        stage_bin=Path(bin_temp)/"bin";stage_bin.mkdir(mode=0o700)
        for command,(script,verb) in COMMANDS.items():
            path=stage_bin/command;path.write_text(wrapper(config,script,verb));path.chmod(0o700)
        try:
            if os.path.lexists(ops) or os.path.lexists(bindir):
                raise ValueError("Destination appeared during staging")
            identity=stage.stat()
            os.rename(stage,ops);installed_identity=(identity.st_dev,identity.st_ino)
            if os.path.lexists(bindir):
                raise ValueError("Command destination appeared during installation")
            os.rename(stage_bin,bindir)
        except BaseException:
            if installed_identity and ops.exists():
                current=ops.stat()
                if (current.st_dev,current.st_ino)==installed_identity:
                    shutil.rmtree(ops)
            raise
    print("Commands directory: "+str(bindir))
    print("Add to this shell: export PATH="+shlex.quote(str(bindir))+':"$PATH"')
    print("Installed source and wrappers. No service was enabled or restarted.")
    print("Next: dsh-preflight, then dsh-prepare <ref> --select; see docs/QUICKSTART.md.")

def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--source-repo",type=Path,required=True)
    parser.add_argument("--ops-home",type=Path,default=Path.home()/".local/share/dsh-termux-ops")
    parser.add_argument("--state-home",type=Path)
    parser.add_argument("--bin-dir",type=Path)
    parser.add_argument("--data-home",type=Path,default=Path.home()/".dsh")
    parser.add_argument("--service",default="dsh-web")
    parser.add_argument("--prefix",type=Path,default=Path(os.environ.get("PREFIX","/data/data/com.termux/files/usr")))
    parser.add_argument("--disable-hooks",action="store_true")
    parser.add_argument("--fence",choices=("none","prebuilt","source"),default="none",
                        help="Python installer defaults to none; release bootstrap defaults to prebuilt")
    parser.add_argument("--fence-binary",type=Path)
    parser.add_argument("--fence-metadata",type=Path)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args();config=plan(args)
    if args.apply:
        apply(config,args.fence_binary,args.fence_metadata)
    else:
        print(json.dumps({"mode":"plan-only","configuration":config,"commands":list(COMMANDS),"service_changes":False},indent=2))

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,__import__("subprocess").SubprocessError) as error:
        print("install:",error,file=sys.stderr);sys.exit(1)
