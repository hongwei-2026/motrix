# 成员 2：完成动作重定向、数据划分和 Mozi SuperMimic 训练

## 目标

核实动作来源，将动作重定向到冻结的 Mozi 19 关节契约，完成训练、checkpoint 导出和 MuJoCo 跟踪精度评测。

## 完成判据

- [ ] 动作来源、许可证、训练/验证/未见划分已记录
- [ ] 至少一段动作重定向回放无明显穿模、越限和帧率错误
- [ ] 完整训练流程可从命令复现
- [ ] 导出 `policy.onnx`、`policy.json`、checkpoint 和 SHA256
- [ ] 报告官方 score、关节 RMSE、根部 RMSE、朝向误差和成功率
- [ ] 训练动作和未见动作分别统计并保留典型失败

## 交付

数据清单、重定向配置、训练配置和日志、checkpoint、MuJoCo 评测 JSON 与 PR。详细说明见 `SuperMimic-Sim2Sim/docs/mozi-team/member-2-training.md`。

