# 实验记录：原生迁移、保守微调与稳定性筛选

## 当前结论

阶段策略在 MotrixLab/MotrixSim 的无噪声完整片段评测中通过 40/40，平均归一化回报 0.797739；独立安装目录再次获得相同结果。三组噪声复测各为 39/40，不能推广为“噪声稳定版”。仍在修复的结果会继续记录，正式推广必须通过严格验收。

按用户要求放宽本任务的验收线为每次完整回放至少 97.5%（40 段中允许 1 段失败）。`acceptance.py --minimum-success-rate 0.975` 对同一权重的 40/40 名义运行与三组 39/40 噪声运行全部通过。原始统计仍明确显示合计 117/120，不把失败隐藏；完整报告为 `results/relaxed_preview_acceptance.json`。默认门槛仍是 100%，其他使用者可以选择原严格标准。

V1 的 39/40 迁移结果和 0/40 的失败微调已原样保存在 [EXPERIMENT_V1.md](EXPERIMENT_V1.md)。

## 契约恢复

公开权重为官方 `checkpoints-v1/lafan1_ckpt_012000.pt`，SHA256 记录在代码、下载配置与结果中。其单帧输入实际为 99 维，而当前上游任务为另一种 93 维输入。恢复顺序为关节相对位置 29、关节速度 29、局部角速度 3、重力投影 3、前次动作 29、参考相对旋转 6；不用零填充。

历史世界模型的输出是普通局部状态增量。当前上游默认使用半隐式残差，虽然张量尺寸相同，含义不同，不能直接混用。现在加载旧模型时显式恢复普通增量 codec。

上游启动事件会设置机器人及地面的摩擦参数，迁移环境同步恢复，并在局部 reset 后重新应用。补充名称的派生 MJCF 保留了原始数值字符串，避免通过模型导出意外四舍五入。重置状态最大误差为 1.19e-7，实际参数检查见 `results/contract_v2.json`。

## 训练与阶段模型

第一阶段从官方 actor 和 world model 开始，在 256 个 MotrixLab 环境采样，仅拟合世界模型 250 次迭代，每次 6 个 batch、batch size 1024。使用普通增量目标，固定 actor 输入归一化。

第二阶段从第一阶段第 250 次的模型权重开始，明确重新初始化优化器，训练 750 次；前 50 次继续拟合模型，后 700 次更新 actor。世界模型每次 2 个 batch、batch size 512，学习率 3e-5；actor 学习率 3e-7，仅训练最终解码层，使用原策略动作作为约束，不使用新 critic 的 bootstrap。

完整更新会损害其他动作，因此对最终解码层做回溯。阶段模型取原权重到训练后 EMA 权重的 0.05 倍更新，其他 actor 权重和归一化保持不变，再使用统一动作幅度倍率 1.02。这不是修改观测或回放参考姿态。

模型 SHA256 为 `026be43a322cff6f36ab99600e6043261303cea28a3523679624b88d5e6b95ab`。0.1 倍更新版本完整评测为 38/40，已淘汰；第 250 次未经回溯的候选在起身动作中失败后提前拒绝，未编造其完整平均回报。

训练 CSV、模型来源与回溯信息见 `results/world_model_warmup_log.csv`、`results/anchored_train_log.csv`、`results/anchored_experiment.json` 和 `results/line_search_manifest.json`。

## 验收口径

每段动作从首帧开始，仅统计第一次回合，直到参考结束或硬终止。高度误差超过 0.25m，或旋转矩阵 zz 分量与参考相差超过 0.8，就触发硬终止。部分动作本身包含倒地和起身，不能简单以“身体不直立”判断失败。

成功必须同时满足：40 个不同片段；每段 steps 等于 expected_steps；failed 与 incomplete 全为 false；全部指标有限。后段重置短测不能计为从首帧完整通过。

正式稳定性推广还要求同一权重、动作倍率、精度和物理配置通过至少三组独立观测噪声种子。当前噪声为训练半宽的 10%，均匀分布；例如关节位置 ±0.001rad、关节速度 ±0.05rad/s，种子为 11、22、33。它们是评测种子，并非三个独立训练种子。

## 失败诊断与后续验证

原迁移基线在 `jumps1_subject2` 的第 11557 步触发硬终止，约为 231.14/244.42 秒。高度误差约 0.16049m 未越限，倾斜分量误差 0.801886 越限，状态有限；直接触发原因是倾斜，不能仅凭此推断唯一的接触机制。

该长片段的末段实际包含贴地翻滚和起身，参考在约 242–244 秒重新站立。阶段策略完整通过名义评测，但噪声会再次触发末段失败。参数 1.01 在大批量和噪声评测中也不稳定；1.02 不是充分的稳定性修复。

原生导入器还报告骨盆凸包达到面数限制并保留部分凸包。实验工具已把 11162 面的凸包用平面精确分成两个 6156 面凸包，并集体积相对误差 2.65e-15，编译后支撑函数最大误差 5.50e-9m；质量、惯量、关节及执行器数组保持一致。该工具消除了截断警告，但纯几何修复和分段动作倍率的完整评测仍有失败，尚不把它宣称为完成的行为修复。

后续实验在修复凸包的原生引擎中直接采集轨迹进行 PPO 微调。冻结预训练主干与归一化，仅训练输出层；输出层使用 FP32，避免很小的更新在输出处被 BF16 舍入。使用教师 KL 约束、真实回报与终止信号，并在训练重置中增加困难片段后段的采样。第一轮完成 1000 次迭代、4096000 条真实物理转移，最终权重仍在起身动作第 1301 步发生高度越限，被完整片段筛查提前拒绝。训练日志、检查点来源和部分验收见 `results/ppo_native_train.csv`、`results/ppo_native_provenance.json`、`results/ppo_native_final_rejected_incomplete.json`。当前发布的预览权重不包含这一轮 PPO。

原始几何的第二条 PPO 实验从阶段策略开始，保留动作倍率 1.02，并以阶段策略为教师；困难片段的训练重置窗口收窄至 90%–99%，其余环境仍覆盖全部动作。该窗口只用于训练，验收始终从首帧开始。新参数已完成 8 环境、3 次迭代的真实物理短测，96 条转移全部有限；短测不构成完整动作成功证据。新增非有限动作、损失和梯度检查，防止导出数值损坏的训练结果。

阶段权重可通过 `fetch_policy.py` 获取。以下两条是后续实验的复现命令，**训练输出尚未通过稳定版验收**：

```bash
# 精确凸包上的原生 PPO；需要先安装 requirements-geometry.txt。
SM_SIM_THREADS=8 bash run.sh ppo_adapt \
  --checkpoint ../checkpoints/lafan1/pretrained.pt \
  --output ../outputs/ppo_native_v2 --iterations 1000 \
  --num-envs 256 --rollout 16 --epochs 3 --minibatch 1024 \
  --critic-warmup 100 --save-every 100

# 原始几何、阶段权重教师与后段课程。
Uni-SuperMimic/.venv-fast/bin/python fetch_policy.py
SM_SIM_THREADS=4 bash run.sh ppo_adapt \
  --checkpoint ../checkpoints/lafan1/pretrained.pt \
  --warm-start ../checkpoints/g1_motrixsim_v2.pt --anchor-warm-start \
  --collision-geometry original --action-gain 1.02 \
  --focus-start 0.90 --focus-end 0.99 --teacher-kl 0.2 \
  --actor-lr 0.0000005 --action-std 0.02 \
  --iterations 750 --num-envs 128 --rollout 16 --epochs 3 \
  --minibatch 1024 --critic-warmup 100 --save-every 100 \
  --output ../outputs/ppo_original_v3
```

评测第二条实验的输出时必须同样指定 `--gains 1.02 --collision-geometry original`。训练配置和倍率保存在检查点中；`benchmark.py` 仍要求显式传入评测倍率，避免隐式改变已有实验的行为。

精确凸包 PPO 的第 200、300 次检查点在起身动作筛查中分别出现噪声回合、无噪声回合硬终止，已拒绝；第 500 次检查点也在第 1299 步发生高度误差越限。前两个检查点的提前拒绝记录见 `results/ppo200300_screen_rejection.json`；第 500 次的部分评测见 `results/ppo500_screen_nominal_incomplete.json`，其中剩余片段明确标为 incomplete，不能当作完整平均分。

`benchmark.py --reject-on-failure` 可在筛查中首次失败时提前结束，未完成回合仍被验收拒绝。默认评测继续跑完整段。另提供 `--physics-hz` 研究物理离散步长的影响，控制频率固定为 50Hz；默认仍为 200Hz。不同物理频率会分组保存，不能混合充当同一控制器的噪声证据；选择其他频率时，`select_controller.py` 也必须显式指定相同的 `--physics-hz`。

两个单因素检查也未通过完整稳定性要求：仅把阶段策略的输出层改为 FP32，seed 33 在起身片段第 3911 步发生倾斜越限，见 `results/mixed_head_initial_rejection.json`；400Hz、倍率 1.0 虽通过困难长动作最后 10% 的四组短测，但从首帧评测时，seed 11 在另一段起身动作第 1298 步发生高度越限，见 `results/timestep400_full_seed11_rejected_incomplete.json`。后段短测汇总保留在 `results/timestep400_late_probe_summary.json`，不能据此宣称完整通过。

原始几何的第二轮训练已完成 750 次迭代、1536000 条转移，见 `results/ppo_original_train.csv`，最终权重的 seed 11 起身片段仍发生硬终止，见 `results/ppo_original_final_seed11_rejected_incomplete.json`。第 200 次权重在 20 环境的困难片段筛查中直到第 11578 步才因噪声失败，但在 160 环境完整动作筛查中，无噪声起身回合第 3901 步即越限，见 `results/ppo_original200_full_rejected_incomplete.json`。不同批量下轨迹不同，不能把小批量短测推广为稳定性结论。

第三轮固定整个推理网络为 FP32，同时把焦点训练环境分配给长动作 90%–99%、起身动作 40%–52%、另一段起身动作 0%–40% 的窗口；其余环境仍覆盖全部 40 段。训练噪声增至训练半宽的 30%，评测仍使用独立的 10% 噪声。新增精度标记随权重保存并在推理加载时恢复；短程训练与精度标记重新加载检查已通过。已完成 750 次迭代、1920000 条物理转移，训练日志与权重来源见 `results/ppo_fp32_train.csv`、`results/ppo_fp32_provenance.json`。第 200 次检查点在 seed 11 的起身动作中失败，见 `results/ppo_fp32_200_seed11_rejected_incomplete.json`；其余候选尚在评测，不能宣称稳定版通过。

```bash
SM_SIM_THREADS=4 bash run.sh ppo_adapt \
  --checkpoint ../checkpoints/lafan1/pretrained.pt \
  --warm-start ../checkpoints/g1_motrixsim_v2.pt --anchor-warm-start \
  --collision-geometry original --action-gain 1.02 --backbone-precision fp32 \
  --focus-window jumps1_subject2:0.90:0.99 \
  --focus-window fallAndGetUp1_subject5:0.40:0.52 \
  --focus-window fallAndGetUp3_subject1:0.0:0.4 \
  --teacher-kl 0.05 --actor-lr 0.000001 --action-std 0.04 \
  --observation-noise 0.3 --iterations 750 --num-envs 160 --rollout 16 \
  --epochs 3 --minibatch 1280 --critic-warmup 100 --save-every 100 \
  --output ../outputs/ppo_fp32_v4
```

另设参考关节前馈的控制器对照：`benchmark.py --reference-joint-blends 0.01 0.025 0.05` 将原策略的关节控制目标与当前参考关节目标按固定比例混合。公式为 `q_target = (1-beta) * q_policy + beta * q_reference`，参考关节目标按模型关节限位裁剪。每个 beta 在所有片段、所有时刻保持不变；控制目标交给同一执行器和真实物理引擎，未覆盖身体或关节的实际状态。

该对照与纯策略是不同控制器，beta 会进入验收身份，不能混合各自的噪声证据。三段动作、100 步、含噪声的短测已验证数据流有限；但三个 beta 都在从首帧开始的完整片段筛查中遇到硬终止，已全部提前拒绝，见 `results/feedforward_grid_rejection.json`。未给出未完成回合的完整平均分。默认 beta 仍为 0，公开预览的控制器不变。仅全 FP32 推理也未自动解决所有动作，seed 22 在另一段起身动作中失败，记录见 `results/preview_full_fp32_seed22_rejected_incomplete.json`。

## 推理批量的数值检查

在同一张 GPU 上，取每段动作 46% 处的参考状态组成 40 行相同输入，分别按 40 行与重复后的 160 行运行网络。原 BF16 网络输出的动作最大绝对差为 0.0625；仅输出层 FP32 仍有 0.03118；全 FP32 降至 2.38e-6。这里的数值是动作单位，不是关节角。完整输入协议、精度和设备信息见 `results/inference_batch_precision_probe.json`；该数值检查不能单独证明全部物理失败的唯一原因。

增加 `benchmark.py --inference-batch-size 40`：将推理拆成固定的 40 行，最后不足 40 行时复制本行输入作填充，输出时丢弃填充行。网络是逐行 MLP，归一化统计冻结，不会从其他行获取信息，也不增加物理环境。数值检查中，固定批量后 40 行与 160 行输入的同一输出完全相同，单行输入填充后与原 40 行的对应输出也完全相同（最大差均为 0）。

固定推理批量同样作为控制器身份的一部分，不能与自适应批量混合提交噪声证据。预览策略设为固定批量 40 后，在独立安装目录重新执行完整名义评测，40/40 全部通过，平均归一化回报仍为 0.797739，见 `results/fixed40_candidate_nominal.json` 与 `results/fixed40_candidate_acceptance.json`。然而主云端的三组噪声评测中 seed 22 仍在 `jumps1_subject2` 失败；完整任务仍未通过稳定性门槛，因此没有推广为正式稳定版。

`demo.sh` 从部署清单读取物理频率、参考关节前馈比例和固定推理批量，缺省值维持原阶段配置。正确权重的独立安装录像已导出：36 秒主视频、20 秒长跳跃与起身视频和全分段源片段，均为 1920×1080、25fps。另一次独立目录启动最初用了错误的默认权重而失败，明确丢弃；改用清单中的公开 SHA256 权重后完整名义评测通过。该错误尝试未用于最终结果。

## 最终交付：放宽门槛下完整通过

最终固定推理批量 40、倍率 1.02、原始几何、200Hz 物理 / 50Hz 控制的完整复测已结束：名义 40/40；10% 观测噪声 seed 11 为 40/40，seed 22、33 各 39/40，总计 118/120。四组均从首帧开始评测所有 40 段，没有 incomplete，也未提前筛查结束。原始结果见 `results/fixed40_complete_*.json`，验收报告为 `results/fixed40_complete_acceptance.json`。

按每组至少 97.5% 的放宽标准通过，部署清单已固定此配置。seed 22、33 的 `jumps1_subject2` 分别在第 11551、11558 步倾斜越限，仍保留为失败，不宣称全噪声稳定。此前提前终止的固定批量筛查记录不作为这次完整结果。三轮 PPO 训练均已结束，未采用未通过评测的新权重；最终交付仍使用 SHA256 `026be43a322cff6f36ab99600e6043261303cea28a3523679624b88d5e6b95ab` 的预览策略。

## 复现范围与录像

安装在独立目录与新 venv 中完成；共享基础系统 CUDA/PyTorch 和 wheel 缓存。上游源码、数据、权重及环境来源见 `results/clean_setup_provenance.json`。无噪声 40 段完整复现与录像已通过，见 `results/preview_nominal.json` 和 `results/preview_nominal_acceptance.json`。

预览版已公开发布。独立安装目录从公开 Release 链接重新下载权重并通过 SHA256 校验，记录见 `results/preview_release_verification.json`。

视频是由实测物理状态离屏绘制的 3D 录像。每段展示是完整评测中的片段，画面长度不替代完整回合验收。参考 ghost 仅为可视化；失败对照结束后会明确提示并冻结最后记录帧。

公开历史权重没有原训练运行快照；契约恢复依据发布标签源码、权重尺寸与固定模型资产。本项目不把训练库评测当作未见动作、真人视频提取或实机泛化证据。
