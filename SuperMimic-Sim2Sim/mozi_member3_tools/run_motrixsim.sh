#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 3 ]]; then
  echo "usage: $0 POLICY_JSON MOZI_RL_ROOT OUTPUT_DIR [STEPS]" >&2
  exit 2
fi

ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
POLICY=$1
MOZI_ROOT=$2
OUTPUT=$3
STEPS=1050
[[ $# -lt 4 ]] || STEPS=$4
PY=python
if [[ -v PYTHON ]] && [[ -n "$PYTHON" ]]; then
  PY=$PYTHON
fi

export MUJOCO_GL=egl
export PYOPENGL_PLATFORM=egl
"$PY" "$ROOT/motrixlab_mozi.py" \
  --policy "$POLICY" \
  --mozi-repo "$MOZI_ROOT" \
  --output-dir "$OUTPUT" \
  --steps "$STEPS" \
  --record
