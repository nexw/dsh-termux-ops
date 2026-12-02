#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export DSH_OPS_HOME="${DSH_OPS_HOME:-$ROOT}"
exec bash "$DSH_OPS_HOME/fence-runner.sh" "$@"
