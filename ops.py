#!/usr/bin/env python3
"""Termux DSH runtime preparation, activation, rollback, and read-only diagnostics."""
from __future__ import annotations
import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from preflight import inspect_environment, pnpm_version, node_preload_option, installed_pnpm_entry

HOME = Path.home()
ROOT = Path(__file__).resolve().parent
INSTALLATION = json.loads((ROOT / "installation.json").read_text()) if (ROOT / "installation.json").is_file() else {}
OPS = Path(os.environ.get("DSH_OPS_HOME", ROOT))
STATE = Path(os.environ.get("DSH_OPS_STATE", INSTALLATION.get("state_home", OPS / "state")))
SOURCE = Path(os.environ.get("DSH_SOURCE_REPO", INSTALLATION.get("source_repo", HOME / "code/deepseek-harness")))
PREFIX = Path(os.environ.get("PREFIX", INSTALLATION.get("prefix", "/data/data/com.termux/files/usr")))
SERVICE = os.environ.get("DSH_WEB_SVC", INSTALLATION.get("service", "dsh-web"))
DATA = Path(os.environ.get("DSH_HOME", INSTALLATION.get("data_home", HOME / ".dsh")))
LEGACY = STATE / "legacy-update.json"
NODE = str(PREFIX / "bin/node")
STAGE = "init"
RUN = None

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except FileNotFoundError:
        return {} if default is None else default

def atomic_json(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = p.with_name(p.name + ".tmp")
    with tmp.open("w") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    tmp.chmod(0o600)
    os.replace(tmp, p)

def stage(name):
    global STAGE
    STAGE = name
    print(f"\n== {name} [{now()}] ==", flush=True)
    if RUN:
        atomic_json(RUN / "status.json", {"status": "running", "stage": name, "at": now()})

def capture(args, cwd=None, env=None):
    return subprocess.check_output([str(x) for x in args], cwd=cwd, env=env, text=True, stderr=subprocess.PIPE).strip()

def execute(args, cwd=None, env=None, timeout=None):
    print("+ " + " ".join(str(x) for x in args), flush=True)
    command = [str(x) for x in args]
    process = subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True)
    try:
        result = process.wait(timeout=timeout or int(os.environ.get("DSH_COMMAND_TIMEOUT", "1800")))
    except BaseException:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        raise
    if result:
        raise subprocess.CalledProcessError(result, command)

def current_runtime():
    p = OPS / "current"
    if not p.exists():
        raise RuntimeError("No active runtime; install and adopt the existing build first")
    return p.resolve()

def runtime_info(runtime):
    return read_json(Path(runtime) / "manifest.json")

def repo_of(runtime):
    return (Path(runtime) / "repo").resolve()

def commit(repo):
    return capture(["git", "rev-parse", "--verify", "HEAD"], repo)

@contextlib.contextmanager
def update_lock():
    (OPS / "locks").mkdir(parents=True, exist_ok=True, mode=0o700)
    with (OPS / "locks/update.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another DSH maintenance operation holds the update lock") from None
        lock.seek(0); lock.truncate(); lock.write(str(os.getpid())); lock.flush()
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)

def service_status():
    p = subprocess.run(["sv", "status", SERVICE], text=True, capture_output=True)
    return p.stdout.strip() or p.stderr.strip()

def service_pid():
    m = re.search(r"^run:.*?\(pid (\d+)\)", service_status())
    return int(m[1]) if m else None

def service_down():
    subprocess.run(["sv", "-w", "30", "down", SERVICE], check=True)
    if service_pid():
        raise RuntimeError("Service did not stop; runtime and data have not been switched")

def service_up():
    execute(["sv", "up", SERVICE])

def recent_url():
    directory = PREFIX / "var/log/sv" / SERVICE
    paths = [p for p in directory.glob("*") if p.is_file() and (p.name == "current" or p.name.startswith("@"))]
    paths.sort(key=lambda p: p.stat().st_mtime_ns, reverse=True)
    for p in paths:
        with p.open("rb") as stream:
            stream.seek(max(0, p.stat().st_size - 128000))
            text = stream.read().decode(errors="replace")
        urls = re.findall(r"http://(?:127\.0\.0\.1|localhost|\[::1\]):\d+/\?token=[A-Za-z0-9_-]+", text)
        if urls:
            return urls[-1]
    return None

def authenticated_page(url):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with opener.open(url, timeout=3) as response:
        body = response.read(4 * 1024 * 1024)
        if response.status != 200 or b"DeepSeek Harness" not in body:
            raise RuntimeError("authenticated page is not ready (HTTP " + str(response.status) + ", encoding " + str(response.headers.get("Content-Encoding")) + ", bytes " + str(len(body)) + ")")

def healthy(runtime, timeout=5):
    deadline = time.monotonic() + timeout
    last = "service is down"
    while True:
        pid = service_pid()
        if pid:
            try:
                env = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
                expected = ("DSH_COMPAT_DIR=" + str(Path(runtime).resolve())).encode()
                if expected not in env:
                    raise RuntimeError("service process uses a different runtime")
                url = recent_url()
                if not url:
                    raise RuntimeError("current access URL is unavailable")
                authenticated_page(url)
                return pid
            except (OSError, urllib.error.URLError, RuntimeError) as error:
                last = str(error).split("http://")[0]  # never include an access token
        if time.monotonic() >= deadline:
            raise RuntimeError("Health check failed: " + last)
        time.sleep(1)

def switch(runtime):
    temporary = OPS / ("current.next-" + str(os.getpid()))
    temporary.symlink_to(Path(runtime).resolve(), target_is_directory=True)
    os.replace(temporary, OPS / "current")

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def verify_build(repo):
    code = """import {pathToFileURL} from 'node:url';
const m=await import(pathToFileURL(process.cwd()+'/scripts/client-build-environment.ts'));
const expected=m.officialClientBuildEnvironment(process.cwd());
console.log(JSON.stringify(m.readClientBuildRecord(process.cwd(),expected).environment));"""
    return json.loads(capture([NODE, "--input-type=module", "-e", code], repo))

def prepare_compat(runtime):
    runtime = Path(runtime)
    for folder in ("shims", "native"):
        (runtime / folder).mkdir(parents=True, exist_ok=True)
    for src in (OPS / "shims").iterdir():
        shutil.copyfile(src, runtime / "shims" / src.name)
    shutil.copyfile(OPS / "require-builtin.cjs", runtime / "native/require-builtin.cjs")
    repo = repo_of(runtime)
    headers = PREFIX / "include/node"
    for source, dest in ((repo / "native/system/packages/entry/src/flock.c", "system.node"), (OPS / "native/fs-publish.c", "fs-publish.node")):
        execute(["clang", "-shared", "-fPIC", "-O2", "-I" + str(headers), "-o", runtime / "native" / dest, source])
    info = {
        "format": 1, "created_at": now(), "repo": str(repo),
        "commit": commit(repo), "version": read_json(repo / "package.json")["version"],
        "node": capture([NODE, "-p", "process.version"]),
        "node_abi": capture([NODE, "-p", "process.versions.modules"]),
        "flock_source_sha256": sha(repo / "native/system/packages/entry/src/flock.c"),
        "files": {str(p.relative_to(runtime)): sha(p) for folder in ("shims", "native") for p in (runtime / folder).iterdir() if p.is_file()},
    }
    atomic_json(runtime / "manifest.json", info)

def verify_compat(runtime):
    info = runtime_info(runtime)
    if info.get("commit") != commit(repo_of(runtime)):
        raise RuntimeError("Runtime checkout moved after preparation")
    if info.get("node_abi") != capture([NODE, "-p", "process.versions.modules"]):
        raise RuntimeError("Node ABI changed; rebuild this runtime with dsh-update")
    for name, digest in info.get("files", {}).items():
        if sha(Path(runtime) / name) != digest:
            raise RuntimeError("Runtime compatibility file changed: " + name)

def deep_probe(runtime):
    verify_compat(runtime)
    verify_build(repo_of(runtime))
    with tempfile.TemporaryDirectory(prefix="dsh-probe-", dir=STATE) as temp:
        env = dict(os.environ, DSH_RUNTIME_DIR=str(runtime), DSH_NODE_ENTRY=str(OPS / "smoke.mjs"),
                   DSH_FS_TEST_ROOT=temp, DSH_HOME=str(Path(temp) / "home"))
        execute([OPS / "launch.sh"], env=env, timeout=60)
    atomic_json(Path(runtime) / "probe.json", {"passed_at": now(), "commit": commit(repo_of(runtime))})

def snapshot_data():
    destination = RUN / "dsh-home.tar.gz"
    if DATA.is_symlink():
        raise RuntimeError("DSH_HOME is a symlink; set DSH_HOME to its real directory before maintenance")
    if DATA.exists():
        with tarfile.open(destination, "w:gz", compresslevel=1) as tar:
            tar.add(DATA, arcname="data", recursive=True)
        destination.chmod(0o600)
    atomic_json(RUN / "data.json", {"path": str(DATA), "existed": DATA.exists()})
    return str(destination) if destination.exists() else None

def restore_data(snapshot, metadata_run):
    metadata = read_json(Path(metadata_run) / "data.json")
    if metadata.get("path") != str(DATA):
        raise RuntimeError("Snapshot DSH_HOME differs from current configuration")
    if DATA.exists():
        saved = DATA.with_name(DATA.name + ".before-restore-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        os.replace(DATA, saved)
        print("Preserved newer data at " + str(saved), flush=True)
    if metadata.get("existed"):
        with tempfile.TemporaryDirectory(prefix=".dsh-restore-", dir=DATA.parent) as temporary:
            with tarfile.open(snapshot, "r:gz") as tar:
                tar.extractall(temporary, filter="fully_trusted")
            os.replace(Path(temporary) / "data", DATA)

def record_good(runtime, previous, snapshot, metadata_run):
    old = read_json(STATE / "good.json")
    info = runtime_info(runtime)
    updated = dict(old, current_runtime=str(runtime), current_ref=info["commit"],
                   current_tag=info["version"], last_good_ref=info["commit"],
                   last_good_tag=info["version"], last_good_at=now(), updated_at=now(),
                   health_verified=True, data_home=str(DATA))
    if str(previous) != str(runtime) and (runtime_info(previous)["commit"] != info["commit"] or not old.get("previous_runtime")):
        updated.update(previous_runtime=str(previous), previous_ref=runtime_info(previous)["commit"],
                       previous_tag=runtime_info(previous)["version"], data_snapshot=snapshot,
                       snapshot_run=str(metadata_run))
    atomic_json(STATE / "good.json", updated)
    atomic_json(LEGACY, updated)

def activate(runtime):
    old = current_runtime()
    running = bool(service_pid())
    stage("stop service and snapshot data")
    switched = False
    snapshot = None
    snapshot_done = False
    try:
        service_down()
        snapshot = snapshot_data()
        snapshot_done = True
        stage("switch runtime and start")
        switch(runtime); switched = True
        service_up()
        healthy(runtime, 90)
        time.sleep(3)
        healthy(runtime, 5)
        record_good(runtime, old, snapshot, RUN)
        if not running:
            service_down()
            print("Validation passed; restored the previously stopped service state")
    except BaseException:
        if switched:
            service_down()
            switch(old)
            if snapshot_done:
                restore_data(snapshot, RUN)
        if running:
            service_up()
            healthy(old, 90)
        raise

def resolve_target(value, offline):
    if not offline:
        execute(["git", "fetch", "origin", "--tags"], SOURCE)
    if value:
        if value.startswith("-"):
            raise ValueError("ref must not start with '-'")
        for candidate in ("refs/tags/" + value, "refs/remotes/origin/" + value, value):
            try:
                return capture(["git", "rev-parse", "--verify", "--end-of-options", candidate + "^{commit}"], SOURCE)
            except subprocess.CalledProcessError:
                pass
        raise RuntimeError("Target ref does not resolve: " + value)
    active = runtime_info(current_runtime())["version"] if (OPS / "current").exists() else "0.0.0"
    allow_alpha = "alpha" in active
    tags = capture(["git", "tag", "-l", "dsh-v*"], SOURCE).splitlines()
    def key(tag):
        m = re.fullmatch(r"dsh-v(\d+)\.(\d+)\.(\d+)(?:-(alpha|rc)\.(\d+))?", tag)
        if not m or (m[4] == "alpha" and not allow_alpha):
            return None
        return tuple(map(int, m.group(1,2,3))) + ({"alpha":0,"rc":1,None:2}[m[4]], int(m[5] or 0))
    choices = [(key(t), t) for t in tags if key(t) is not None]
    if not choices:
        raise RuntimeError("No release tags found; pass an explicit ref")
    target = max(choices)[1]
    print("Selected release: " + target)
    return capture(["git", "rev-parse", "--verify", "refs/tags/" + target + "^{commit}"], SOURCE)

def dependency_build_policy(repo):
    policy = {}
    active = False
    for line in (repo / "pnpm-workspace.yaml").read_text().splitlines():
        if line == "allowBuilds:":
            active = True
            continue
        if not active:
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            break
        match = re.fullmatch(r"  (.+): (true|false)", line)
        if not match:
            raise RuntimeError("Unsupported allowBuilds syntax; review the release before executing install scripts")
        policy[match[1].strip("'\\\"")] = match[2] == "true"
    expected = {"esbuild","lefthook","node-pty","koffi","@deepseek-ai/dsh-subprocess-local@file:packages/subprocess/subprocess-local"}
    new_enabled = {name for name, enabled in policy.items() if enabled} - expected
    if new_enabled:
        raise RuntimeError("New enabled build scripts require maintenance review: " + ", ".join(sorted(new_enabled)))
    for name in ("esbuild","lefthook","node-pty","koffi"):
        if policy.get(name) is not True:
            raise RuntimeError("Required native build is not enabled by the release: " + name)
    root = read_json(repo / "package.json")
    scripts = root.get("scripts",{})
    if any(name in scripts for name in ("preinstall","install","prepare")):
        raise RuntimeError("New root lifecycle scripts require maintenance review")
    if scripts.get("postinstall") not in (None,"node scripts/install-lefthook.mjs"):
        raise RuntimeError("Root postinstall changed; review before running it")
    # Preserve strict dependency-script review even though installation was deferred.
    for modules in (repo / "node_modules/.pnpm").glob("*/node_modules"):
        paths = []
        for child in modules.iterdir():
            if child.name.startswith("@") and not child.is_symlink() and child.is_dir():
                paths.extend(child.iterdir())
            else:
                paths.append(child)
        for path in paths:
            if path.is_symlink() or not (path / "package.json").is_file():
                continue
            package = read_json(path / "package.json")
            if any(k in package.get("scripts",{}) for k in ("preinstall","install","postinstall")):
                name = package["name"]
                if not any(selector == name or selector.startswith(name+"@") for selector in policy):
                    raise RuntimeError("Dependency lifecycle is not reviewed in allowBuilds: " + name)
    return policy

def install_and_build(runtime):
    repo = repo_of(runtime)
    stage("host preflight")
    report = inspect_environment(repo, PREFIX)
    if not report["ready"]:
        raise RuntimeError("Host prerequisites failed: " + ", ".join(report["errors"]) + "; run dsh-preflight")
    pin = pnpm_version(read_json(repo / "package.json"))
    candidates = [SOURCE / "node_modules/pnpm/bin/pnpm.mjs", PREFIX / "lib/node_modules/pnpm/bin/pnpm.mjs"]
    pnpm = next((p for p in candidates if p.exists() and read_json(p.parent.parent / "package.json").get("version") == pin), candidates[-1])
    env = dict(os.environ, REPO=str(repo), npm_config_android_ndk_path="")
    options = os.environ.get("NODE_OPTIONS", "")
    env["NODE_OPTIONS"] = node_preload_option(OPS / "compat/build/lefthook-resolve-shim.cjs") + (" " + options if options else "")
    stage("frozen dependency install")
    execute([NODE, pnpm, "install", "--frozen-lockfile", "--ignore-scripts"], repo, env)
    pnpm = installed_pnpm_entry(repo,pin,pnpm)
    stage("review deferred dependency scripts")
    dependency_build_policy(repo)
    execute([NODE, pnpm, "rebuild", "esbuild", "lefthook"], repo, env)
    stage("native dependency repair")
    execute(["bash", OPS / "native-repair.sh"], repo, dict(os.environ, REPO=str(repo)))
    for package in ("sharp", "node-pty", "koffi"):
        packages = list((repo / "node_modules/.pnpm").glob(package + "@*/node_modules/" + package))
        if not packages:
            raise RuntimeError("Required native dependency is missing: " + package)
        for path in packages:
            execute([NODE, "-e", "require(process.argv[1]); console.log('native dependency OK')", path], repo)
    stage("reviewed workspace postinstall")
    workspace = read_json(repo / "packages/subprocess/subprocess-local/package.json")
    if workspace.get("scripts",{}).get("postinstall") != "node scripts/ensure-spawn-helper.mjs":
        raise RuntimeError("Subprocess workspace postinstall changed; review required")
    execute([NODE,pnpm,"--filter","@deepseek-ai/dsh-subprocess-local","run","postinstall"],repo,env)
    if read_json(repo / "package.json").get("scripts",{}).get("postinstall"):
        execute([NODE,pnpm,"run","postinstall"],repo,env)
    stage("official build")
    execute(["bash", OPS / "build.sh"], repo, dict(os.environ, DSH_WEB_REPO=str(repo)))

def bootstrap(args):
    global SOURCE
    SOURCE = Path(args.source_repo).expanduser().resolve()
    if not (SOURCE / ".git").exists():
        raise RuntimeError("bootstrap requires a Git DSH checkout")
    if (OPS / "current").exists() or (OPS / "current").is_symlink():
        raise RuntimeError("current already exists; bootstrap will not replace it")
    stage("verify existing build for bootstrap")
    verify_build(SOURCE)
    runtime = OPS / "runtimes" / ("baseline-" + commit(SOURCE)[:12])
    runtime.mkdir(parents=True, mode=0o700)
    (runtime / "repo").symlink_to(SOURCE, target_is_directory=True)
    prepare_compat(runtime)
    deep_probe(runtime)
    switch(runtime)
    print("Prepared baseline only; service and last-good state were not changed")

def prepare_candidate(args):
    stage("resolve target")
    target = resolve_target(args.ref, args.offline)
    runtime = OPS / "runtimes" / (target[:12] + "-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    runtime.mkdir(parents=True, mode=0o700)
    stage("create isolated worktree")
    execute(["git", "worktree", "add", "--detach", runtime / "repo", target], SOURCE)
    install_and_build(runtime)
    stage("prepare compatibility and behavior probes")
    prepare_compat(runtime)
    deep_probe(runtime)
    return runtime

def prepare(args):
    if args.select and ((OPS / "current").exists() or (OPS / "current").is_symlink()):
        raise RuntimeError("--select is for first preparation only; current already exists")
    runtime = prepare_candidate(args)
    if args.select:
        switch(runtime)
    print("Prepared runtime: " + str(runtime))
    print("Service, business data and last-good state were not changed")

def update(args):
    current_runtime()
    if args.adopt_current:
        stage("validate existing runtime")
        runtime = current_runtime()
        deep_probe(runtime)
    else:
        runtime = prepare_candidate(args)
    activate(runtime)
    print("Healthy runtime: " + str(runtime), flush=True)

def rollback(args):
    if args.ref not in (None, "previous"):
        return update(argparse.Namespace(adopt_current=False, offline=args.offline, ref=args.ref))
    good = read_json(STATE / "good.json")
    previous = good.get("previous_runtime")
    if not previous or not Path(previous).exists():
        raise RuntimeError("No previous validated runtime exists yet; pass an explicit release ref")
    target = Path(previous)
    stage("verify previous runtime")
    deep_probe(target)
    old = current_runtime()
    running = bool(service_pid())
    stage("stop and preserve current data")
    service_down()
    own_snapshot = snapshot_data()
    changed = False
    try:
        stage("restore previous data and runtime")
        # The snapshot belongs to the transition that made the current runtime good.
        restore_data(good.get("data_snapshot"), good["snapshot_run"])
        switch(target); changed = True
        service_up(); healthy(target, 90)
        time.sleep(3); healthy(target, 5)
        record_good(target, old, own_snapshot, RUN)
        if not running:
            service_down()
    except BaseException:
        service_down()
        switch(old)
        # Restore the data captured before this rollback attempt.
        restore_data(own_snapshot, RUN)
        if running:
            service_up(); healthy(old, 90)
        raise

def profile_warnings(pid):
    if not pid:
        return []
    try:
        stat = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        age = time.clock_gettime(time.CLOCK_BOOTTIME) - int(stat[19]) / os.sysconf("SC_CLK_TCK")
        started = time.time() - age - 2
        log = PREFIX / "var/log/sv" / SERVICE / "current"
        with log.open("rb") as stream:
            stream.seek(max(0,log.stat().st_size-128000))
            lines=stream.read().decode(errors="replace").splitlines()
        entries=[]
        for line in lines:
            m=re.match(r"(\S+) ([A-Za-z0-9_-]+) \(([^)]+)\): failed to import:", line)
            if m:
                stamp=dt.datetime.strptime(m[1],"%Y-%m-%d_%H:%M:%S.%f").replace(tzinfo=dt.timezone.utc).timestamp()
                if stamp >= started:
                    entries.append({"entry":m[2],"package":m[3],"status":"failed to import"})
        return entries
    except (OSError,ValueError,IndexError):
        return [{"status":"unable to inspect current boot's optional entry warnings"}]

def doctor(args):
    runtime = current_runtime()
    info = runtime_info(runtime)
    errors = []
    for action in (lambda: verify_compat(runtime), lambda: verify_build(repo_of(runtime))):
        try:
            action()
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as e:
            errors.append(str(e))
    good = read_json(STATE / "good.json")
    if good.get("current_runtime") != str(runtime):
        errors.append("runtime has not completed health adoption")
    try:
        pid = healthy(runtime)
        health = "authenticated HTTP OK"
    except RuntimeError as e:
        pid = service_pid()
        health = str(e)
        errors.append(health)
    result = {"utc": now(), "local": dt.datetime.now().astimezone().isoformat(),
              "runtime": str(runtime), "repo": str(repo_of(runtime)), "commit": info.get("commit"),
              "version": info.get("version"), "node_now": capture([NODE,"-p","process.version"]),
              "node_at_build": info.get("node"), "service_pid": pid, "health": health,
              "pnpm_required": read_json(repo_of(runtime) / "package.json").get("packageManager"),
              "pnpm_installed": read_json(repo_of(runtime) / "node_modules/pnpm/package.json").get("version"),
              "last_good": good.get("last_good_tag"), "previous": good.get("previous_tag"),
              "last_good_at": good.get("last_good_at"), "last_run": read_json(STATE / "last-run.json"),
              "optional_profile_entries": profile_warnings(pid),
              "fence": "LD_PRELOAD approximation; direct syscalls/static binaries are not isolated",
              "warnings": errors}
    if args.deep:
        deep_probe(runtime)
        result["deep_probes"] = "passed"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if errors else 0

def logged(operation):
    global RUN
    with update_lock():
        RUN = STATE / "runs" / dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        RUN.mkdir(parents=True, mode=0o700)
        log = RUN / "run.log"
        print("Maintenance log: " + str(log), flush=True)
        saved_out, saved_err = os.dup(1), os.dup(2)
        with log.open("ab", buffering=0) as stream:
            os.dup2(stream.fileno(), 1); os.dup2(stream.fileno(), 2)
            try:
                operation()
                status = {"status":"success","stage":STAGE,"at":now(),"run":str(RUN)}
            except BaseException as e:
                import traceback
                traceback.print_exc()
                status = {"status":"failed","stage":STAGE,"at":now(),"run":str(RUN),"error":str(e)}
                raise
            finally:
                sys.stdout.flush(); sys.stderr.flush()
                if "status" in locals():
                    atomic_json(RUN / "status.json", status)
                    atomic_json(STATE / "last-run.json", status)
                os.dup2(saved_out,1); os.dup2(saved_err,2); os.close(saved_out); os.close(saved_err)
                print(log.read_text()[-12000:], flush=True)

def main():
    os.umask(0o077)
    def interrupted(signum, frame):
        raise KeyboardInterrupt("maintenance interrupted by signal " + str(signum))
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, interrupted)
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command", required=True)
    u=sub.add_parser("update"); u.add_argument("ref",nargs="?"); u.add_argument("--offline",action="store_true"); u.add_argument("--adopt-current",action="store_true")
    r=sub.add_parser("rollback"); r.add_argument("ref",nargs="?"); r.add_argument("--offline",action="store_true")
    d=sub.add_parser("doctor"); d.add_argument("--deep",action="store_true")
    sub.add_parser("url")
    p=sub.add_parser("prepare"); p.add_argument("ref",nargs="?"); p.add_argument("--offline",action="store_true"); p.add_argument("--select",action="store_true")
    f=sub.add_parser("preflight"); f.add_argument("--json",action="store_true")

    b=sub.add_parser("bootstrap"); b.add_argument("--source-repo",required=True)
    args=parser.parse_args()
    for key,value in {"PREFIX":PREFIX,"DSH_OPS_HOME":OPS,"DSH_OPS_STATE":STATE,"DSH_SOURCE_REPO":SOURCE,"DSH_HOME":DATA,"DSH_WEB_SVC":SERVICE}.items():
        os.environ[key] = str(value)
    os.environ["PATH"] = str(PREFIX / "bin") + os.pathsep + os.environ.get("PATH","")
    if INSTALLATION.get("disable_hooks"):
        os.environ.setdefault("DSH_LEFTHOOK_TERMUX_BIN",str(OPS / "compat/build/lefthook-disabled.sh"))
    if args.command == "preflight":
        report=inspect_environment(SOURCE,PREFIX)
        if args.json:
            print(json.dumps(report,indent=2))
        else:
            for item in report["checks"]:
                label="OK" if item["ok"] else "ERROR" if item["required"] else "WARN"
                print(label + " " + item["name"] + ": " + item["detail"])
        return 0 if report["ready"] else 1

    if args.command == "url":
        healthy(current_runtime())
        print(recent_url())
        return 0
    if args.command == "doctor":
        if args.deep:
            STATE.mkdir(parents=True,exist_ok=True,mode=0o700)
            with update_lock():
                return doctor(args)
        return doctor(args)
    if "dsh-fence" in os.environ.get("LD_PRELOAD",""):
        raise RuntimeError("Run host maintenance outside the DSH tool fence")
    logged(lambda: bootstrap(args) if args.command=="bootstrap" else prepare(args) if args.command=="prepare" else update(args) if args.command=="update" else rollback(args))
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("dsh-ops: maintenance interrupted; inspect last-run.json", file=sys.stderr)
        sys.exit(130)
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print("dsh-ops: " + str(error), file=sys.stderr)
        sys.exit(1)
