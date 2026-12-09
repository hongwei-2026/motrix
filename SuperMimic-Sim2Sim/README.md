# G1 SuperMimic：MotrixLab 迁移与微调对照

将 Uni-SuperMimic 公开预训练策略接入 MotrixLab 的 `DirectEnv`，用 MuJoCo 与原生 MotrixSim 对同一组 G1 动作做物理回放、完整片段评测和微调对照，并导出 3D 视频与截图。

本项目选择的研究问题是：**历史预训练策略能否在观测、控制频率和机器人资产保持一致时直接跨引擎运行；短时微调是否有益。**

## 本次实测结果

- UniLab/MuJoCo：**40/40** 段完整完成，平均归一化回报 **0.8277**。
- MotrixLab/MotrixSim：**39/40（97.5%）** 段完整完成，平均归一化回报 **0.7972**。`jumps1_subject2` 在 231.14 秒提前硬终止，原片段长 244.42 秒。
- 300 次微调后的策略：**0/40** 段完整完成，平均归一化回报 **0.0255**。该模型已保留作失败对照，默认演示继续使用迁移后的原预训练策略。

展示的 `dance1_subject1`、`jumps1_subject1`、`walk1_subject1` 在 MotrixLab 中均完整通过。以上是一次无噪声评测的实测值，不代表多随机种子鲁棒性。

观看 [36 秒 3D 对照视频](media/supermimic_sim2sim_demo.mp4)，查看 [舞蹈截图](media/dance1_subject1_mid.png)、[跳跃截图](media/jumps1_subject1_peak.png) 和 [实验记录](EXPERIMENT.md)。

另附 [12 秒微调失败对照](media/finetune_failure_comparison.mp4) 与 [实验结果图](media/experiment_summary.png)。失败策略终止后，视频会明确标注并停留在最后一帧。

![G1 跳跃的 MuJoCo 与 MotrixLab/MotrixSim 物理运行对照](media/jumps1_subject1_peak.png)

## 交付内容

- `legacy_contract.py`：恢复公开 checkpoint 实际使用的 99 维观测及特征顺序。
- `motrixlab_g1.py`：MotrixLab 环境、关节与执行器映射、四元数转换、reset 和真实物理 step。
- `evaluate.py`：从每段动作首帧开始评测，仅统计首次回合，保存逐动作指标及真实轨迹。
- `fine_tune.py`：从预训练 actor 开始，在 MotrixLab 采样，训练世界模型、critic 和策略，导出 checkpoint。
- `render_demo.py`：将实测轨迹渲染为带参考动作的 3D 对照视频。
- `results/`：实验结果、运行环境及训练日志。
- `media/`：3D 视频、动作截图和实验图。

## 技术要点

公开 `checkpoints-v1/lafan1_ckpt_012000.pt` 的单帧观测为 99 维，历史长度为 10，未来动作条件为 730 维，输出为 29 个关节动作。最新上游代码使用另一种 93 维观测，不能直接加载该历史权重。

本项目依据权重发布标签的源码恢复：关节相对位置 29、关节速度 29、机身局部角速度 3、重力投影 3、前次动作 29、相对参考姿态的旋转表示 6。所有特征均由当前仿真状态和参考动作计算。

MotrixLab 的四元数顺序为 `xyzw`，SuperMimic 状态序列化为 `wxyz`。控制周期为 0.02 秒，物理步长为 0.005 秒。关节目标使用上游默认姿态及逐关节 action scale，并按名称绑定执行器。

参考姿态只用于回合 reset。回合内的机器人由策略输出与物理引擎驱动。视频蓝色 ghost 是参考动作的可视化；为便于比较，它的水平位置与策略机器人对齐，不参与物理或控制。3D 图像由 MuJoCo/EGL 绘制，右侧机器人的状态来自 MotrixLab/MotrixSim 的实际物理运行。

## 复现

已验证环境为 Ubuntu 22.04、Python 3.12.3、PyTorch 2.8.0+cu128 和 NVIDIA GPU。具体包版本与 GPU 记录在 `results/runtime.json`。安装脚本固定两个上游提交、数据集 revision 和权重 SHA256。

先安装 FFmpeg 与 EGL/OpenGL 系统库：

```bash
apt-get update -qq
apt-get install -y ffmpeg libegl1 libgl1 libglib2.0-0 fonts-dejavu-core
```

在本目录执行：

```bash
bash setup.sh

# 完整 40 段动作：MuJoCo 基线与 MotrixLab 迁移。
bash run.sh evaluate --backend mujoco \
  --checkpoint ../checkpoints/lafan1/pretrained.pt \
  --output ../outputs/mujoco_baseline
bash run.sh evaluate --backend motrixlab \
  --checkpoint ../checkpoints/lafan1/pretrained.pt \
  --output ../outputs/motrixlab_baseline

# 展示舞蹈、跳跃和行走各 12 秒；时间标记保留动作中的实际时间。
bash run.sh render_demo \
  --results ../outputs/motrixlab_baseline \
  --baseline ../outputs/mujoco_baseline \
  --output ../outputs/video --start 6 --seconds 12

# 微调与独立评测。
TORCHDYNAMO_DISABLE=1 bash run.sh fine_tune \
  --checkpoint ../checkpoints/lafan1/pretrained.pt \
  --output ../outputs/finetune_seed0 --iterations 300 --num-envs 256
bash run.sh evaluate --backend motrixlab \
  --checkpoint ../outputs/finetune_seed0/final.pt \
  --output ../outputs/motrixlab_finetuned
```

默认目录布局为本目录下的 `Uni-SuperMimic/` 与 `MotrixLab/`。`run.sh` 会进入上游目录，使配置中的相对资源路径保持正确。可用 `SM_UPSTREAM` 和 `SM_PYTHON` 指定已有环境。首次编译需要等待；`TORCHDYNAMO_DISABLE=1` 可关闭编译，保持相同计算逻辑。

## 评测口径与范围

每段动作从首帧开始，不加观测与动作噪声，运行至片段结束或硬终止。成功指完整片段未触发相对参考动作的高度/倾斜偏差终止；部分动作本身包含倒地和起身，不能简单将机器人不直立判为失败。逐动作 `steps`、`expected_steps`、`failed`、`incomplete` 一并保存，提前 reset 不计作持续成功。

本实验使用 LAFAN1 的 40 段训练库动作，尚未覆盖未见真人视频的姿态提取、重定向与泛化评测，也未进行实机验证。公开历史权重未附原训练运行快照，因此恢复依据是发布标签源码、权重实际尺寸和公开模型资产；这一来源限制在结果中保留。

预训练权重及上游贡献见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。实现与实验由 hongwei-2026 使用 AI 辅助完成。
