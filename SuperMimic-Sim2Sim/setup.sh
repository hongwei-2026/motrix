#!/usr/bin/env bash
# Reproduce the tested AutoDL Ubuntu 22.04 / Python 3.12 / torch 2.8 CUDA 12.8 runtime.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ -f /etc/network_turbo ]]; then source /etc/network_turbo >/dev/null 2>&1; fi
export PATH="/root/miniconda3/bin:$HOME/.local/bin:$PATH"
export UV_CACHE_DIR=${UV_CACHE_DIR:-$ROOT/.cache/uv}
export HF_HOME=${HF_HOME:-$ROOT/.cache/huggingface}
export UV_HTTP_TIMEOUT=${UV_HTTP_TIMEOUT:-120}
export UV_HTTP_RETRIES=${UV_HTTP_RETRIES:-8}
UNI_PIN=da1f0a57e23d0dc59f52365c46cfbce9c8db2be3
MXL_PIN=b59ac406dff4a9ee02b601ef98f994322fac02ae
command -v uv >/dev/null || python -m pip install --index-url https://pypi.org/simple uv
export GIT_LFS_SKIP_SMUDGE=1
for pair in "Uni-SuperMimic:$UNI_PIN" "MotrixLab:$MXL_PIN"; do
  repo=${pair%%:*}; rev=${pair#*:}
  if [[ ! -d "$ROOT/$repo/.git" ]]; then
    git clone --filter=blob:none --no-checkout "https://github.com/Motphys/$repo.git" "$ROOT/$repo"
    if [[ "$repo" == MotrixLab ]]; then
      git -C "$ROOT/$repo" sparse-checkout set motrix_env_core motrix_env_motrixsim
    fi
    git -C "$ROOT/$repo" checkout "$rev"
  fi
  [[ $(git -C "$ROOT/$repo" rev-parse HEAD) == "$rev" ]] || { echo "Unexpected $repo revision; refusing to change existing checkout" >&2; exit 1; }
done
UPSTREAM=$ROOT/Uni-SuperMimic
if [[ ! -x "$UPSTREAM/.venv-fast/bin/python" ]]; then
  uv venv --system-site-packages --python python3.12 "$UPSTREAM/.venv-fast"
fi
PY=$UPSTREAM/.venv-fast/bin/python
if ! "$PY" -c 'import torch; assert torch.__version__.startswith("2.8.0"); assert torch.cuda.is_available()'; then
  uv pip install --python "$PY" --index-url https://download.pytorch.org/whl/cu128 torch==2.8.0
fi
# Explicit wheel set: current upstream's lock now requests torch 2.14, which is
# unnecessary for this validated legacy checkpoint port. Do not resync that lock.
uv pip install --python "$PY" --index-url "${SM_PYPI_INDEX:-https://pypi.org/simple}" --no-deps -r "$ROOT/requirements-runtime.txt"
uv pip install --python "$PY" --no-deps --no-binary imageio-ffmpeg imageio-ffmpeg==0.6.0
uv pip install --python "$PY" --no-deps --index-url https://pypi.motphys.com/simple 'motrixsim-core===1.0.1.dev143439+nightly'
uv pip install --python "$PY" --no-deps -e "$ROOT/MotrixLab/motrix_env_core" -e "$ROOT/MotrixLab/motrix_env_motrixsim" array-api-compat==1.15.0
mkdir -p "$ROOT/checkpoints/lafan1" "$ROOT/outputs"
WEIGHT=$ROOT/checkpoints/lafan1/pretrained.pt
if [[ ! -f "$WEIGHT" ]]; then
  curl -fL --retry 3 https://github.com/Motphys/Uni-SuperMimic/releases/download/checkpoints-v1/lafan1_ckpt_012000.pt -o "$WEIGHT.part"
  echo "2ee3cb2a4e4c12518087bd595a23e6ab9a0e47e2f53170d14dc449539f8a8ff3  $WEIGHT.part" | sha256sum --check
  mv "$WEIGHT.part" "$WEIGHT"
fi
echo "2ee3cb2a4e4c12518087bd595a23e6ab9a0e47e2f53170d14dc449539f8a8ff3  $WEIGHT" | sha256sum --check
"$PY" "$ROOT/fetch_assets.py" --upstream "$UPSTREAM"
bash "$ROOT/run.sh" python - <<'PY'
import runpy
p=runpy.run_path('tools/prepare_supermimic_assets.py')
p['generate_robot_xml']()
p['validate_motions']();p['validate_robot']();p['validate_scene']()
PY
echo 'Setup complete. Use run.sh for evaluation, training and video export.'
