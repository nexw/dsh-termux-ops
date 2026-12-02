#!/usr/bin/env python3
"""Exercise only basic fence behavior; this cannot prove kernel isolation."""
import os
from pathlib import Path
import subprocess
import tempfile

ops=Path(__file__).parent
runner=ops/"fence-runner.sh"
with tempfile.TemporaryDirectory(prefix="dsh-fence-test-",dir=None) as temp:
    root=Path(temp); ws=root/"workspace"; outside=root/"outside"
    ws.mkdir();outside.mkdir();(ws/"tmp").mkdir()
    env=dict(os.environ,TMPDIR=str(ws/"tmp"),DSH_WS="/")
    malformed=subprocess.run(["bash",str(runner),"--bind"],env=env,capture_output=True)
    assert malformed.returncode==125
    missing=subprocess.run(["bash",str(runner),"--","/system/bin/sh","-c","exit 0"],env=env,capture_output=True)
    assert missing.returncode==125
    bad=root/"invalid library.so";bad.write_text("fixture")
    for value in (str(bad),"relative-library.so"):
        rejected=subprocess.run(["bash",str(runner),"--bind",str(ws),str(ws),"--","/system/bin/sh","-c","exit 0"],
                                env=dict(env,DSH_FENCE_SO=value),capture_output=True)
        assert rejected.returncode==125
    shell='printf ok > "$1/allowed"; if (printf bad > "$2/denied") 2>/dev/null; then exit 9; fi; test "$DSH_WS" = "$1"'
    command=["bash",str(runner),"--ro-bind","/","/","--dev","/dev","--bind",str(ws),str(ws),"--","/system/bin/sh","-c",shell,"probe",str(ws.resolve()),str(outside)]
    result=subprocess.run(command,cwd=ws,env=env,capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
    assert (ws/"allowed").read_text()=="ok"
    assert not (outside/"denied").exists()
print("PASS malformed input, missing workspace, stale DSH_WS replacement, allowed write and basic outside-write denial")
