#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
UPSTREAM=${SM_UPSTREAM:-$ROOT/Uni-SuperMimic}
PYTHON=${SM_PYTHON:-$UPSTREAM/.venv-fast/bin/python}
export PYTHONPATH="$ROOT:$UPSTREAM/src:$UPSTREAM/tasks/g1_super_mimic/src:${PYTHONPATH:-}"
export MUJOCO_GL=egl IMAGEIO_FFMPEG_EXE=/usr/bin/ffmpeg PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=8
cd "$UPSTREAM"
ACTION=${1:-evaluate}
shift || true
case "$ACTION" in
  evaluate|render_demo|fine_tune|ppo_adapt|benchmark|verify_contract|interpolate_policy|fetch_policy|acceptance) exec "$PYTHON" "$ROOT/$ACTION.py" "$@" ;;
  python) exec "$PYTHON" "$@" ;;
  *) echo "Usage: bash run.sh {evaluate|render_demo|fine_tune|benchmark|verify_contract|interpolate_policy|fetch_policy|acceptance|python} [arguments]" >&2; exit 2 ;;
esac
