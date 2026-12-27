# G1 SuperMimic：MotrixLab Sim2Sim

> **赛道一已更新为 Mozi 构型。** 当前页面保留已完成的 G1 技术基线；新版三人协作目标、学习路线、成功标准和具体分工见 [Mozi SuperMimic 项目总说明](docs/mozi-team/README.md)。

## Mozi 最新成果

成员 2 的推荐 Mozi 策略已在全新云机用种子 7–11、42 独立复现，六组均通过 13/13 Sim2Real 压力场景且 0 跌倒。成员 3 已将同一冻结 ONNX 接入 MotrixLab + MotrixSim：1050 步闭环 0 跌倒，joint MAE 0.05069 rad，并生成真实 MotrixSim 状态的离屏录像。

- [成员 2 / 3 最终复现报告](docs/mozi-team/member-2-3-final-report.md)
- [MotrixSim 复现命令](mozi_member3_tools/README.md)
- [MotrixSim 原始结果](results/mozi_member3_motrixsim/report.json)
- [Mozi MotrixSim 演示视频](media/mozi_motrixsim.mp4)

![Mozi MotrixSim](media/mozi_motrixsim_middle.png)

**按放宽后的验收口径，成果已完成：最终固定批量配置名义回放 40/40；三组噪声回放分别 40/40、39/40、39/40（总计 118/120），达到每组至少 97.5% 的标准。仍有长跳跃动作偶发失败，因此将其标为带稳定性限制的 v2-preview。**

将官方 G1 预训练策略迁移到 MotrixLab / MotrixSim，恢复历史输入与世界模型契约，开展真实物理评测、保守微调和 3D 录像。选题聚焦跨引擎迁移与可验证的控制器改进。

## 已验证的阶段成果

- UniLab/MuJoCo 原策略：40/40，平均归一化回报 0.827701。
- MotrixLab 对齐后的原迁移基线：39/40，回报 0.797382。
- 保守微调 + 1.02 动作倍率：40/40，回报 0.797739；在独立安装目录再次完整复现。
- 最终固定推理批量 40：无噪声 40/40，独立安装复现 40/40，归一化回报 0.797739；三组 10% 观测噪声分别 40/40、39/40、39/40，总计 118/120。seed 22、33 的长跳跃片段末段仍有倾斜越限，**未宣称所有片段零失败**。
- 采用每次完整评测至少 97.5% 的放宽门槛后，名义运行与三组独立噪声种子均通过；最终机器可读报告见 [fixed40 acceptance](results/fixed40_complete_acceptance.json)。该标准允许每组至多 1 个片段失败，不允许未完成的评测。部署清单已采用这一固定批量配置。
- 历史自适应批量噪声结果为每组 39/40，总计 117/120，保留在 [历史验收报告](results/relaxed_preview_acceptance.json)，与最终固定批量结果分别记录。

回报差异很小，本阶段改善主要体现在无噪声完整片段的通过数。原始 JSON、训练 CSV 和独立环境记录均在 [results/](results/) 中。

观看 [36 秒 1080p 原生物理轨迹视频](media/fixed_batch40_full_preview.mp4)，查看 [固定批量跳跃截图](media/fixed_batch40_mid.png)、[固定批量长跳跃与起身视频](media/fixed_batch40_jumps_getup.mp4)、[实验记录](EXPERIMENT.md) 和 [V1 原始实验](EXPERIMENT_V1.md)。旧版首轮视频仍保留在 media/。

另附 [长片段末段翻滚及起身录像](media/jumps_getup_nominal.mp4)。它来自通过整段验收的无噪声运行；参考动作在最后重新站立。

![G1 跳跃](media/jumps1_subject1_peak.png)

## 在 Ubuntu / NVIDIA 云主机复现

已验证 Ubuntu 22.04、Python 3.12.3、PyTorch 2.8.0+cu128、RTX PRO 6000 Blackwell。独立目录和新 venv 的复现共享基础系统 PyTorch 与 wheel 缓存，详见 [环境来源](results/clean_setup_provenance.json)。

```bash
apt-get update -qq
apt-get install -y ffmpeg libegl1 libgl1 libglib2.0-0 fonts-dejavu-core
git clone --depth 1 --branch codex/supermimic-sim2sim https://github.com/hongwei-2026/motrix.git
cd motrix/SuperMimic-Sim2Sim
bash setup.sh
bash demo.sh
```

`demo.sh` 下载并校验阶段权重，先跑全部 40 段动作并严格验收；通过后生成 `outputs/final_demo_video/` 和 `outputs/final_demo_jump_video/`。提前失败或未完成的回合不会被当作成功，也不会继续生成“通过”录像。

## 实现与实验入口

- `contract.py` / `legacy_contract.py`：恢复 99 维观测、10 帧历史、730 维未来条件和原始增量世界模型。
- `motrixlab_g1.py`：原生 MotrixLab DirectEnv、名称映射、四元数转换、重置和真实动力学 step。
- `benchmark.py`：完整片段、参数对照和独立噪声种子的批量评测。
- `actor_loader.py`：恢复权重标注的推理精度，并可将网络推理固定为 40 行；批量数值差异与实测范围见实验记录。
- `fine_tune.py` / `interpolate_policy.py`：恢复预训练世界模型，约束输出层更新，再回溯筛选更新幅度。
- `acceptance.py` / `select_controller.py`：默认要求全部通过，也支持用户指定最低成功率；任何不完整回合、NaN 与不同配置混测仍会被拒绝。
- `render_demo.py`：通过 GPU EGL 将实测 qpos 导出为 3D 视频；可显示参考 ghost 与明确的失败停帧提示。
- `collision_hulls.py` / `compound_hulls.py`：正在验证的碰撞网格处理工具；额外依赖 SciPy 1.18.1，阶段默认控制器尚未使用。
- `ppo_adapt.py`：原生真实动力学 PPO 训练工具；已完成三轮超过 700 万真实物理转移，但候选仍未通过全部片段，拒绝记录和训练数据公开保留。

参考姿态仅在回合重置时写入；回合内机器人由策略、关节控制与 MotrixSim 物理驱动。录像用 MuJoCo/EGL 绘制 MotrixSim 的实测状态。蓝色 ghost 可选、仅供显示，不参与控制。阶段演示关闭 ghost，以便清楚观察实际机器人。

数据为 LAFAN1 训练库的 40 段动作，不作为未见真人视频泛化或实机部署的证据。部分参考动作本身包含翻滚和起身，成功按相对参考的高度与倾斜偏差评定，且必须从首帧完成整段。

上游来源与许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。实现与实验由 hongwei-2026 使用 AI 辅助完成。
