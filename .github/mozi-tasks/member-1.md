# 成员 1：冻结 Mozi 模型契约并完成双引擎资产自检

## 目标

从官方 `mozi_rl` 固定版本取得 Mozi V1.1（19 DoF）模型和执行器参数，完成 MuJoCo 与 MotrixSim 的统一关节契约和资产加载。

## 完成判据

- [ ] 记录 `mozi_rl` commit、模型 ID、许可证和资产哈希
- [ ] `doctor` 报告 19 DoF、19 action、0.02 s policy dt
- [ ] 19 关节顺序、轴、正方向、限位、默认角和动作缩放已机器可读
- [ ] MuJoCo 与 MotrixSim 均可加载并完成逐关节正负小动作测试
- [ ] 坐标系、四元数、物理频率和执行器差异已记录
- [ ] 更新并由三人确认 `MOZI_CONTRACT.md`

## 交付

模型清单、joint map、执行器配置、自检日志、截图和 PR。详细说明见 `SuperMimic-Sim2Sim/docs/mozi-team/member-1-assets.md`。

