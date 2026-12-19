# 成员 2 进度记录：MuJoCo 侧数据、全量训练与评测（2026-12-19）

对应主任务 #4（成员 2：完成动作重定向、数据划分和全量训练）。本页只记录已经产生文件的结果；官方 score、
交叉复现和 MotrixSim 侧都还没有做。

## 对照任务卡的完成判据

| 判据 | 状态 | 证据 |
|---|---|---|
| 动作来源、许可证、训练/验证/未见划分已记录 | 完成 | `data/mozi/motion_sources.md`、`train_manifest.json`、`unseen_manifest.json`、`validation_manifest.json` |
| 至少一段动作重定向回放无明显穿模、越限和帧率错误 | 完成（11 段都检查了） | `results/mozi/retarget/replay_check.md`、`data/mozi/reexport_report.json` |
| 完整训练流程可从命令复现 | 完成 | `configs/mozi/TRAINING.md`、`training_runs.json`（50 次训练的命令、种子、步数） |
| 导出 `policy.onnx`、`policy.json`、checkpoint 和 SHA256 | 完成 | `checkpoints/mozi/FROZEN_SET.md`、`SHA256SUMS` |
| 报告官方 score、关节 RMSE、根部 RMSE、朝向误差和成功率 | 部分完成：官方 score 未计算 | `results/mozi/mujoco/tracking_metrics_*.md` |
| 训练动作和未见动作分别统计并保留典型失败 | 完成 | `results/mozi/README.md` |

## 结果概要

- 动作：11 段都来自 mozi_rl@db66e77 自带的已重定向动作（moziv1.0），按 moziv1.1 重导出后使用。9 段训练、2 段未见
  （tiktok、tieshankao）。没有单独的验证集，原因写在 `validation_manifest.json` 里。许可证按上游说明是
  “仅限学习、研究与技术展示”，不属于 GPLv3。
- 训练：9 个训练动作各有至少一个通过 13 场景压测、且在留出种子 7–11 上全部 13/13 的单动作模型；9 动作合并策略
  有 4 个这样的模型。合计 21 个冻结模型，50 次训练里 27 次通过压测、21 个稳健，失败的都留在记录里。
- 跟踪精度（MuJoCo）：单动作模型在各自动作上全部跑完并达标，关节 RMSE 0.042–0.084 rad。4 个合并策略在 9 段训练动作上
  合计 35/36 跑完并达标（其中 3 个的关节 RMSE 约 0.06 rad；`20261215_212716` 在 jazz_dance 上超限，平均 0.126 rad），
  但在 2 段未见动作上 0/8 达标：关节 RMSE 0.20–0.24 rad，其中两个策略在 tiktok 上跌倒。这是目前最明显的短板。

## 还没解决的

1. 官方任务回报（normalized return）没有计算，目前只有几何误差和成功率。
2. 权重包和视频在 Release `mozi-mujoco-r1`（成员 2 的 fork `lmj0209/motrix`：
   https://github.com/lmj0209/motrix/releases/tag/mozi-mujoco-r1），带每个文件的 SHA256；还没有其他成员下载核对过。
   权重包内置了上游的参考动作，仅限学习、研究与技术展示。
3. 未见动作上的泛化差。正在做的实验：只用 9 段训练动作做左右镜像和变速得到增强副本（18 段 / 36 段训练集），
   并设置只加迭代步数的对照组；结果出来后单独提 PR。未见动作不参与任何选择。
4. 没有从原始人体数据重新做重定向：用的是上游已经重定向好的动作，只做了 V1.1 重导出和回放检查。
   上游重定向工具依赖很重（JAX、GVHMR），需要单独的环境。
5. 还没有其他成员交叉复现。

## 交给成员 3 的东西

- 单动作模型：`checkpoints/mozi/FROZEN_SET.md` 每个动作一行。
- 合并策略基线：`train_v11_9/20261218_112013` 和 `train_v11_9/20261215_204811`，两者在 MuJoCo 里都能把 11 段动作
  跑完不跌倒；`20261215_220956`、`20261215_212716` 可作对照（在 tiktok 上会跌倒）。
- MuJoCo 侧的同格式指标（完整步数、是否跑完、关节 RMSE、根部 RMSE、根部朝向误差、失败步和原因）：
  `results/mozi/mujoco/tracking_metrics_*.csv`，可直接和 MotrixSim 的结果并排比较。
- 测试动作清单：`data/mozi/train_manifest.json`、`unseen_manifest.json`。
