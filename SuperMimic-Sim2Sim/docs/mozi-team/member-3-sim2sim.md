# 成员 3：MotrixSim 接入、Sim2Sim 评测与最终集成

## 你负责的事情是什么

你负责证明成员 2 训练出的同一个 Mozi 策略，迁移到 MotrixSim 后还能工作，并把差异量化出来。你也是最终演示和报告的集成人：统一运行完整测试、保存原始结果、录制视频，并把失败说清楚。

你不是单纯“录屏的人”。Sim2Sim 的核心是保证两个引擎收到相同含义的观测和动作，再用相同测试集比较结果。

## 先学什么

1. [Mozi Sim2Sim 工具说明](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/tools.md)：重点看 `tools/sim2sim.py`、policy JSON 和 stress 模式；
2. [Mozi 模型与策略契约](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/model/README.md)：核对观测、动作和控制周期；
3. [MotrixLab](https://github.com/Motphys/MotrixLab)：学习 DirectEnv 生命周期、reset/step 和原生仿真后端；
4. [MuJoCo Python 文档](https://mujoco.readthedocs.io/en/stable/python.html)：理解状态读取和离屏渲染；
5. [Mozi Safety Guide](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/safety.md)：为后续真机接口保留限幅、急停和频率检查；
6. 当前仓库的 [G1 实验记录](../../EXPERIMENT.md)：学习如何保存完整回合、失败原因和机器可读验收结果。

看完以后，你应该能解释：为什么“窗口里能动”不等于 Sim2Sim 成功；为什么观测补零可能让网络加载但行为崩溃；为什么同一 checkpoint 在不同控制频率下不是同一个实验。

## 具体任务

### 1. 建立统一加载接口

- 从成员 1 的文件读取关节映射，不在代码里复制第二份顺序；
- 从成员 2 的 `policy.json` 读取观测、动作、归一化和推理精度；
- 启动时检查 checkpoint 哈希、模型 ID、DoF、控制频率和维度；
- 契约不匹配时立即报错，不能用静默截断或补零继续运行。

### 2. 做分层检查

按顺序排查：

1. 两个引擎的默认状态是否一致；
2. 同一个关节目标产生的方向是否一致；
3. 同一静态状态生成的观测向量是否逐项一致；
4. 同一观测输入的策略输出是否一致；
5. 单步物理响应是否接近；
6. 最后再比较完整动作。

每一层保存数值差异。这样遇到翻倒时，可以知道是映射、策略还是动力学造成的。

### 3. 做完整基准评测

使用成员 2 冻结的同一批训练、验证和未见动作，在 MuJoCo 和 MotrixSim 中从首帧运行完整回合。结果 JSON 至少包含：

```text
checkpoint_sha256
robot_contract_version
engine / engine_version
seed
motion_id
expected_steps / completed_steps
success / failure_reason
normalized_return
joint_rmse_rad
root_rmse_m
root_orientation_error
```

不要只挑成功视频，也不要因为一个动作失败就停止剩余全部动作；完整结果需要知道总样本量。

### 4. 做鲁棒性测试

在基准通过后逐项加入质量、摩擦、执行器、传感噪声、控制延迟和外力扰动。先单因素，再做组合压力测试。每个变量写清采样范围和随机种子。

域随机化用于训练时，由成员 2 配置；你负责使用未参与训练的种子进行独立评测，避免用训练回合证明泛化。

### 5. 录视频和整理报告

- 至少录制一个常规动作、一个高动态动作、一个未见动作；
- 同一动作最好提供 MuJoCo / MotrixSim 并排或同时间轴对比；
- 保留一个典型失败视频，并标记失败时间和指标；
- 视频必须来自实际仿真状态，不能用参考姿态覆盖机器人；
- README 中把 G1 基线视频和 Mozi 最终视频明确分开。

### 6. 为真机预留安全接口

只准备接口和预检，不在没有线下授权、急停和老师指导时直接下发真机动作。接口需包含：观测检查、推理频率、关节限幅、速度/力矩限幅、通信超时、站立准备和急停。真机结果单独记录，不能与仿真结果混写。

## 你的成功标准

- 同一 checkpoint 在两个引擎都能加载，契约错误会明确失败；
- 观测和动作映射有逐项自动检查，不依赖人工猜测；
- 完整测试集无 incomplete 和 NaN；
- MuJoCo 与 MotrixSim 输出同格式跟踪 score、RMSE 和成功率；
- 对性能下降最大的动作给出可复现失败记录和初步原因；
- 至少完成三类动作视频、截图和一份对比报告；
- 使用新目录从 README 命令完成一次复现；
- 真机接口通过静态安全检查，但在实际硬件验证前明确标记“未完成 Sim2Real”。

## 需要成员 1 提供什么

- 两个引擎的模型入口和 joint map；
- 坐标系、四元数、单位、控制频率和执行器说明；
- 模型版本与已知差异。

## 需要成员 2 提供什么

- 冻结 checkpoint、ONNX、policy JSON 和 SHA256；
- 观测与动作的逐项定义；
- 数据划分和同一测试动作清单；
- MuJoCo 基准结果及运行命令。

## 不属于你的主任务

不要为了让 MotrixSim 视频更好看而修改参考动作、覆盖状态或降低阈值。发现契约错误交给成员 1；发现策略能力不足交给成员 2；确认属于引擎差异后再在自己的分支做有记录的适配或微调实验。

## PR 检查清单

- [ ] checkpoint、模型和配置身份检查齐全
- [ ] 关节、观测和动作逐项对齐测试通过
- [ ] MuJoCo / MotrixSim 使用同一测试集
- [ ] 完整回合、样本量和随机种子齐全
- [ ] 跟踪 score、RMSE、成功率和差值齐全
- [ ] 鲁棒性变量与范围齐全
- [ ] 成功与失败视频均有
- [ ] 真机接口含限幅、超时和急停设计

