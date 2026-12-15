# 成员 2：动作重定向、数据划分与 SuperMimic 全量训练

## 你负责的事情是什么

你负责把人体动作变成 Mozi 能跟踪的参考轨迹，并完成从数据准备到 checkpoint 导出的完整训练。你的工作决定老师问的“动作是不是 Bones seed”“跟踪精度 score 是多少”能不能得到有证据的回答。

不要只交一个权重文件。必须让别人知道权重用什么数据、什么模型版本、什么配置训练出来，并能重新运行。

## 先学什么

1. [Mozi SuperMimic / Dance 指南](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/tasks/dance.md)：重点看动作重定向、训练和导出；
2. [Mozi 工具说明](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/tools.md)：理解 `motion_retarget.py` 和 `train_supermimic.py`；
3. [Mozi 模型契约](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/model/README.md)：训练输入输出必须和成员 1 的版本一致；
4. [Uni-SuperMimic](https://github.com/Motphys/Uni-SuperMimic)：理解参考动作、历史观测、策略与评测的关系；
5. [LAFAN1 Retargeting Dataset](https://huggingface.co/datasets/lvhaidong/LAFAN1_Retargeting_Dataset)：了解当前 G1 基线的数据来源；
6. [PyTorch Reproducibility](https://pytorch.org/docs/stable/notes/randomness.html)：学习如何记录种子和复现实验。

看完以后，你应该能解释：动作重定向和策略训练不是一件事；训练动作与未见动作必须分开；reward 高不一定代表关节误差小；人体动作的骨架来源必须有清晰出处。

## 具体任务

### 1. 核实动作来源

先回答老师的问题：当前要用的动作到底来自 Bones seed、LAFAN1、视频提取还是 `mozi_rl` 示例。为每个动作记录：

```text
动作名称
原始来源 URL / 文件 ID
许可证或使用说明
原始格式和帧率
是否进入训练集
重定向产物哈希
```

不能因为文件名相似就说它来自 Bones seed。没有证据时写“来源待核实”。

### 2. 划分数据

建立互不重叠的清单：

```text
data/mozi/train_manifest.json
data/mozi/validation_manifest.json
data/mozi/unseen_manifest.json
```

训练集用于优化；验证集用于选 checkpoint；未见动作集只能在模型冻结后评测。不要把在未见动作上的失败拿回去反复调参后仍称为“未见”。

### 3. 完成动作重定向

先用一段简单动作跑最小闭环：

```bash
python tools/motion_retarget.py tools/sample_motion/hiphop_dance.pkl \
  --motion_name hiphop_demo
```

逐步检查脚底穿透、关节越限、身体朝向、根部高度和动作速度。重定向结果要在不加载策略时单独回放，避免把数据错误误判为训练失败。

### 4. 完成全量训练

模型和数据确认后运行：

```bash
python -m rl.scripts.doctor --require-bam
python tools/train_supermimic.py --motion_name hiphop_demo
```

这是示例入口，正式实验要把动作集合、随机种子、训练步数、机器人契约版本和超参数写入配置。至少保存：训练曲线、最终和候选 checkpoint、`policy.onnx`、`policy.json`、运行日志和环境版本。

### 5. 测跟踪精度

每个动作都输出同一套指标：完整成功与否、归一化回报、关节角 RMSE、根部位置 RMSE、朝向误差和失败 step。分别汇总训练动作、验证动作和未见动作。

报告中要写公式或引用代码位置。例如整体 RMSE 是按所有时间步计算，还是先算每段 RMSE 再平均，两种结果可能不同。不要把 normalized return 乘 100 后称为“准确率”。

## 你的成功标准

- 数据来源、许可证和训练/验证/未见划分清晰；
- 至少一段动作的重定向回放无明显穿模、关节越限和帧率错误；
- 完整动作集合能够启动并完成训练；
- 从冻结配置导出可加载的 `policy.onnx` 和 `policy.json`；
- checkpoint 带 SHA256，并绑定成员 1 的模型契约版本；
- MuJoCo 侧完整评测没有 incomplete 或 NaN；
- 输出训练动作和未见动作的独立指标表及典型失败；
- 另一个组员能按文档复现至少一次短训练和一次评测。

## 需要成员 1 提供什么

- 最终 19 关节顺序、限位、默认姿态和执行器参数；
- 模型 ID、commit 和动作缩放；
- 模型变更通知。契约变化后，旧 checkpoint 默认失效，除非重新验证。

## 需要交给成员 3 什么

```text
policy.onnx
policy.json
checkpoint SHA256
训练配置与机器人契约版本
观测向量逐项定义
动作输出定义和缩放
MuJoCo 完整评测 JSON
测试动作清单
```

## 不属于你的主任务

你不需要维护另一套 MotrixSim XML，也不要在 Sim2Sim 失败时直接改变成员 3 的评测阈值。先判断问题来自策略、模型映射还是引擎差异，再由对应负责人修改。

## PR 检查清单

- [ ] 每个动作有来源和授权说明
- [ ] 训练、验证、未见动作清单互不混淆
- [ ] 重定向配置和回放证据齐全
- [ ] 训练命令、种子、依赖和日志齐全
- [ ] checkpoint、ONNX、JSON 和 SHA256 齐全
- [ ] 跟踪 score、RMSE、成功率和失败案例齐全
- [ ] 至少一名组员完成交叉复现

