| policy | motion | split | steps (done/expected) | completed | tracking collapsed | success | joint RMSE (rad) | legs RMSE | arms RMSE | joint MAE (rad) | worst joint | worst joint MAE (deg) | joint peak error (deg) | root RMSE (m) | root xy RMSE (m) | root z RMSE (m) | root final offset (m) | root ori err mean (deg) | failure |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| aug36_seed19_17000_e2048 | tiktok | unseen | 1654/1654 | yes | yes | no | 0.1921 | 0.1262 | 0.2856 | 0.1269 | right_shoulder_pitch | 16.2 | 74.1 | 0.072 | 0.072 | 0.004 | 0.053 | 20.5 | tracking collapse: MAE 0.127>0.110rad |
| aug36_seed19_17000_e2048 | tieshankao | unseen | 811/811 | yes | yes | no | 0.1632 | 0.0960 | 0.2508 | 0.1107 | left_shoulder_pitch | 23.7 | 41.9 | 0.019 | 0.019 | 0.004 | 0.017 | 7.0 | tracking collapse: MAE 0.111>0.110rad; left_shoulder_pitch 23.7>22.0deg |

## 按策略汇总（在其评测的全部动作上平均）

| policy | motions | completed | success | joint RMSE mean (rad) | root RMSE mean (m) | root ori err mean (deg) |
|---|---|---|---|---|---|---|
| aug36_seed19_17000_e2048 (all) | 2 | 2/2 | 0/2 | 0.1777 | 0.045 | 13.7 |
| aug36_seed19_17000_e2048 (unseen) | 2 | 2/2 | 0/2 | 0.1777 | 0.045 | 13.7 |
