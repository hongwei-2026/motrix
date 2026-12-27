# Mozi 未见动作泛化增强（2026-12-27）

本目录保存成员 2 的增广训练与冻结验收原始结果。推荐策略为 policy.onnx，训练时只使用 9 段既有训练动作的镜像与 1.15 倍速副本；tiktok 和 tieshankao 从未进入训练清单。

## 推荐策略

- 运行：train_v11_36，seed 19，17,000 iterations，2,048 environments
- SHA256：f534ee0a6947558d2d43925c20aed32517f619d7f0ea11f8e0fb1809542962c0
- 训练动作：9/9 完整，9/9 达标，平均 joint RMSE 0.0662 rad
- 压力门：seeds 42、7、8、9、10、11 均 13/13，合计 78/78
- 未见动作：2/2 完整、0 跌倒，但严格门槛 0/2
  - tiktok：joint MAE 0.1269 rad（门槛 0.110 rad）
  - tieshankao：joint MAE 0.1107 rad，最差关节 23.7°（门槛 0.110 rad / 22°）

相较旧策略约 0.20–0.24 rad 的未见动作 MAE，这一轮有明显改善，但不能写成“未见泛化已通过”。没有官方 normalized return 评分器，因此这里只报告仓库内可复核的跟踪指标和压力门。

## 对照候选

| 候选 | 训练动作 | 未见动作 | 结论 |
|---|---:|---:|---|
| 36 段，seed 19，512 env | 0/9 | 0/2 | 样本预算只有基线四分之一，拒绝 |
| 36 段，seed 19，2,048 env | 9/9 | 0/2 | 推荐；鲁棒且最接近泛化门 |
| 54 段，seed 19，2,048 env | 9/9 | 0/2 | 慢速增强导致 tiktok 跌倒，拒绝 |
| 36 段，seed 20，2,048 env | 9/9 | 0/2 | 未见 MAE 0.139 / 0.132，弱于推荐策略 |

## 文件说明

- `policy.onnx`、`policy.json`、`policy_contract.json`：推荐冻结策略及部署契约
- `train_metrics.*`、`unseen_metrics.*`：推荐策略逐动作跟踪指标
- `stress_seeds.json`：推荐策略 6 个种子的 13 场景压力门结果；多动作 ONNX 明确绑定 `freestyle_dance` 作为名义压力参考
- `seed20_*`、`aug54_*`：失败对照的原始验收结果
- `augmentation_report_*.json`、`train_v11_*.json`：增广 FK 检查和实际训练清单

