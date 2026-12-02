#!/usr/bin/env bash
# Official host -> client -> Vite build, using the installed pinned pnpm.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
OPS="${DSH_OPS_HOME:-$SCRIPT_DIR}"
REPO="${DSH_WEB_REPO:-${DSH_SOURCE_REPO:-$HOME/code/deepseek-harness}}"
REPO=$(readlink -f "$REPO")
[ -d "$REPO" ] || { echo "repo missing: $REPO" >&2; exit 1; }
if [[ "${LD_PRELOAD:-}" == *dsh-fence* ]]; then
  echo "Build must run from host maintenance, outside dsh-fence" >&2; exit 1
fi
mkdir -p "$OPS/locks"
key=$(printf '%s' "$REPO" | sha256sum | cut -c1-20)
exec 9>"$OPS/locks/build-$key.lock"
flock -n 9 || { echo "Another build is using $REPO" >&2; exit 1; }
if [ -e "$OPS/current/repo" ] && [ "$(readlink -f "$OPS/current/repo")" = "$REPO" ] && sv status "${DSH_WEB_SVC:-dsh-web}" 2>/dev/null | grep -q '^run:'; then
  echo "Refusing to rebuild the running service directory; use dsh-update --offline <ref>" >&2
  exit 1
fi
cd "$REPO"
PNPM="$REPO/node_modules/pnpm/bin/pnpm.mjs"
[ -r "$PNPM" ] || PNPM="${PREFIX:-/data/data/com.termux/files/usr}/lib/node_modules/pnpm/bin/pnpm.mjs"
expected=$(node -p 'require("./package.json").packageManager?.replace(/^pnpm@/,"").split("+")[0] || ""')
actual=$(node "$PNPM" --version)
[ "$actual" = "$expected" ] || { echo "pnpm mismatch: installed $actual, required $expected; install dependencies first" >&2; exit 1; }
if [ -n "${DSH_BUILD_HEAP_MB:-}" ]; then
  [[ "$DSH_BUILD_HEAP_MB" =~ ^[1-9][0-9]*$ ]] || { echo "DSH_BUILD_HEAP_MB must be a positive integer" >&2; exit 2; }
  export NODE_OPTIONS="${NODE_OPTIONS:+$NODE_OPTIONS }--max-old-space-size=$DSH_BUILD_HEAP_MB"
elif [[ "${NODE_OPTIONS:-}" != *--max-old-space-size* && "${NODE_OPTIONS:-}" != *--max_old_space_size* ]]; then
  export NODE_OPTIONS="${NODE_OPTIONS:+$NODE_OPTIONS }--max-old-space-size=4096"
fi
export DSH_CLIENT_BUILD_PROFILE=official DSH_CLIENT_TITLE='DeepSeek Harness'
DSH_CLIENT_COMMIT_HASH=$(git rev-parse --short=7 HEAD 2>/dev/null)
export DSH_CLIENT_COMMIT_HASH
DSH_CLIENT_VERSION=$(node -p 'require("./package.json").version')
export DSH_CLIENT_VERSION
rm -f .dsh-build/client-build-environment.json
echo "Build $DSH_CLIENT_VERSION $DSH_CLIENT_COMMIT_HASH; pnpm $actual"
node -e 'console.log("Default heap MiB:", Math.round(require("node:v8").getHeapStatistics().heap_size_limit/1048576))'
# Use the repository host script; its explicitly configured compiler cap remains upstream-owned.
node "$PNPM" run build:lib:host
node "$PNPM" run build:lib:client
(cd apps/web && node node_modules/vite/bin/vite.js build)
grep -q '<title>DeepSeek Harness</title>' apps/web/dist/index.html
grep -q 'DeepSeek Harness' packages/client/ui-layout/lib/client.js
grep -q 'sidebar.brand.name' packages/client/ui-brand-official/lib/client.js
node --input-type=module -e '
import { pathToFileURL } from "node:url"
const m = await import(pathToFileURL(process.cwd()+"/scripts/client-build-environment.ts"))
const expected=m.officialClientBuildEnvironment(process.cwd())
m.writeClientBuildRecord(process.cwd(),expected)
m.readClientBuildRecord(process.cwd(),expected)
console.log("Official build record verified")
'
