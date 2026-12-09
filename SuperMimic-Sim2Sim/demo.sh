#!/usr/bin/env bash
# Evaluate before recording: a failed controller must never be presented as passed.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ -f /etc/network_turbo ]]; then source /etc/network_turbo >/dev/null 2>&1; fi
cd "$ROOT"
[[ -x Uni-SuperMimic/.venv-fast/bin/python ]] || bash setup.sh
export SM_DEPLOY_MANIFEST=${SM_DEPLOY_MANIFEST:-$ROOT/deployment.json}
POLICY=${SM_POLICY_PATH:-$ROOT/checkpoints/g1_motrixsim_v2.pt}
NAME=${SM_DEMO_NAME:-final_demo}
bash run.sh python "$ROOT/fetch_policy.py" --manifest "$SM_DEPLOY_MANIFEST" --output "$POLICY"
GAIN=$(bash run.sh python -c 'import json,os; print(json.load(open(os.environ["SM_DEPLOY_MANIFEST"]))["action_gain"])')
PRECISION=$(bash run.sh python -c 'import json,os; print(json.load(open(os.environ["SM_DEPLOY_MANIFEST"])).get("inference_precision", "checkpoint"))')
GEOMETRY=$(bash run.sh python -c 'import json,os; print(json.load(open(os.environ["SM_DEPLOY_MANIFEST"])).get("collision_geometry", "original"))')
FLOOR_GAIN=$(bash run.sh python -c 'import json,os; p=json.load(open(os.environ["SM_DEPLOY_MANIFEST"])); print("" if p.get("floor_gain") is None else p["floor_gain"])')
PHYSICS_HZ=$(bash run.sh python -c 'import json,os; print(json.load(open(os.environ["SM_DEPLOY_MANIFEST"])).get("physics_hz", 200))')
REFERENCE_BLEND=$(bash run.sh python -c 'import json,os; print(json.load(open(os.environ["SM_DEPLOY_MANIFEST"])).get("reference_joint_blend", 0.0))')
INFERENCE_BATCH=$(bash run.sh python -c 'import json,os; print(json.load(open(os.environ["SM_DEPLOY_MANIFEST"])).get("inference_batch_size", 0))')
OPTIONS=(--collision-geometry "$GEOMETRY" --physics-hz "$PHYSICS_HZ"
  --reference-joint-blends "$REFERENCE_BLEND" --inference-batch-size "$INFERENCE_BATCH")
if [[ -n "$FLOOR_GAIN" ]]; then OPTIONS+=(--floor-gain "$FLOOR_GAIN"); fi
TORCHDYNAMO_DISABLE=1 bash run.sh benchmark \
  --checkpoints "$POLICY" --gains "$GAIN" --precision "$PRECISION" "${OPTIONS[@]}" \
  --output "$ROOT/outputs/${NAME}_eval" \
  --record dance1_subject1 jumps1_subject1 walk1_subject1 jumps1_subject2
bash run.sh python "$ROOT/acceptance.py" \
  --metrics "$ROOT/outputs/${NAME}_eval/candidate_00/metrics.json" \
  --output "$ROOT/outputs/${NAME}_eval/acceptance.json"
bash run.sh render_demo --results "$ROOT/outputs/${NAME}_eval/candidate_00" \
  --output "$ROOT/outputs/${NAME}_video" --start 6 --seconds 12 --ghost-alpha 0
bash run.sh render_demo --results "$ROOT/outputs/${NAME}_eval/candidate_00" \
  --clips jumps1_subject2 --output "$ROOT/outputs/${NAME}_jump_video" --start 224 --seconds 20 \
  --ghost-alpha 0 --note 'Reference includes floor roll and get-up'
echo "Videos: $ROOT/outputs/${NAME}_video/ and $ROOT/outputs/${NAME}_jump_video/"
