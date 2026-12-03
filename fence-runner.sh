#!/usr/bin/env bash
# Userspace approximation only: no mount/PID namespaces or kernel write boundary.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
OPS="${DSH_OPS_HOME:-$SCRIPT_DIR}"
FENCE_SO="${DSH_FENCE_SO:-$OPS/build/dsh-fence.so}"
ws=""
seen_sep=false
cmd=()
need() { [ "$#" -ge 3 ] || { echo "dsh-fence-runner: missing arguments for $1" >&2; exit 125; }; }
while [ "$#" -gt 0 ]; do
  case "$1" in
    --) shift; seen_sep=true; cmd=("$@"); break ;;
    --bind)
      need "$@"
      if [ -n "$ws" ] || [ "$2" != "$3" ]; then
        echo "dsh-fence-runner: exactly one same-path workspace bind is supported" >&2
        exit 125
      fi
      ws="$2"; shift 3 ;;
    --ro-bind) need "$@"; shift 3 ;;
    --dev|--proc|--tmpfs)
      [ "$#" -ge 2 ] || { echo "dsh-fence-runner: missing path" >&2; exit 125; }
      shift 2 ;;
    --unshare-pid|--die-with-parent) shift ;;
    *) echo "dsh-fence-runner: unsupported argument $1" >&2; exit 125 ;;
  esac
done
if [ "$seen_sep" != true ] || [ "${#cmd[@]}" -eq 0 ] || [ -z "$ws" ]; then
  echo "dsh-fence-runner: workspace bind and command are required" >&2
  exit 125
fi
if [[ "$ws" != /* ]] || [ ! -d "$ws" ]; then
  echo "dsh-fence-runner: workspace must be an existing absolute directory" >&2
  exit 125
fi
export DSH_WS
DSH_WS=$(readlink -f "$ws")
[[ "$FENCE_SO" = /* ]] || { echo "dsh-fence-runner: fence library must be an absolute path" >&2; exit 125; }
case "$FENCE_SO" in
  *[[:space:]:]*) echo "dsh-fence-runner: LD_PRELOAD library path cannot contain whitespace or ':'" >&2; exit 125 ;;
esac
[ -f "$FENCE_SO" ] || { echo "dsh-fence-runner: missing fence library" >&2; exit 125; }
TERMUX_EXEC_SO="${PREFIX:-/data/data/com.termux/files/usr}/lib/libtermux-exec-ld-preload.so"
[ -f "$TERMUX_EXEC_SO" ] || TERMUX_EXEC_SO="${PREFIX:-/data/data/com.termux/files/usr}/lib/libtermux-exec.so"
[ -f "$TERMUX_EXEC_SO" ] || { echo "dsh-fence-runner: missing termux-exec library" >&2; exit 125; }
preload="${LD_PRELOAD:-}"
preload="${preload// /:}"
case ":$preload:" in *":$FENCE_SO:"*) ;; *) preload="$FENCE_SO${preload:+:$preload}" ;; esac
case ":$preload:" in *":$TERMUX_EXEC_SO:"*) ;; *) preload="$preload${preload:+:}$TERMUX_EXEC_SO" ;; esac
export LD_PRELOAD="$preload" DSH_FENCE_MODE=ld-preload-approximate
exec "${cmd[@]}"
