#!/usr/bin/env bash
# One launch definition for the CLI, runit, and compatibility probes.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
OPS="${DSH_OPS_HOME:-$SCRIPT_DIR}"
RUNTIME="${DSH_RUNTIME_DIR:-$OPS/current}"
RUNTIME=$(readlink -f "$RUNTIME")
REPO=$(readlink -f "$RUNTIME/repo")
export DSH_COMPAT_DIR="$RUNTIME"
export DSH_RUNTIME_REPO="$REPO"
[ -r "$REPO/apps/cli/lib/bin.js" ] || { echo "dsh-run: built CLI missing in $REPO; use dsh-update" >&2; exit 1; }
for shim in fs-link-shim.cjs rg-android-shim.mjs require-builtin-android-shim.mjs flock-android-shim.mjs subprocess-android-inspector.mjs attachment-android-durability.mjs; do
  [ -r "$RUNTIME/shims/$shim" ] || { echo "dsh-run: missing $shim" >&2; exit 1; }
done
cd "$REPO"
exec "${PREFIX:-/data/data/com.termux/files/usr}/bin/node" --expose-internals \
  --require="$RUNTIME/shims/fs-link-shim.cjs" \
  --import="$RUNTIME/shims/rg-android-shim.mjs" \
  --import="$RUNTIME/shims/require-builtin-android-shim.mjs" \
  --import="$RUNTIME/shims/flock-android-shim.mjs" \
  --import="$RUNTIME/shims/subprocess-android-inspector.mjs" \
  --import="$RUNTIME/shims/attachment-android-durability.mjs" \
  "${DSH_NODE_ENTRY:-$REPO/apps/cli/lib/bin.js}" "$@"
