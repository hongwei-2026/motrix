# 成员 2 / 成员 3 最终复现报告（2026-12-27）

## 结论

成员 2 的推荐 Mozi 策略已在一台全新云机完成独立交叉复现；成员 3 已把同一个冻结 ONNX 接入 MotrixLab + MotrixSim，完成 1050 步闭环评测和离屏录像。

- 策略：train_v11_9/20261218_112013/policy.onnx
- SHA256：8a5f4580ad9cfc9922a685b5d8f3d31c261dcf3bd8c127c51d4b0bf015befabb
- 机器人契约：moziv1.1-1128，19 DoF / 19 actions，50 Hz policy，250 Hz physics
- ONNX 契约：mozi-supermimic-v1，944 维观测

## 成员 2：独立复现

全新环境首先运行 python -m rl.scripts.doctor --require-bam，确认模型、BAM、CUDA 和版本契约。随后使用上游 tools/sim2sim.py --stress 对冻结策略运行种子 42，并用未参与选择的种子 7–11 交叉复核。

| 种子 | 通过场景 | 跌倒 | 名义 joint MAE | 全场景最差关节 MAE |
|---:|---:|---:|---:|---:|
| 7 | 13/13 | 0 | 0.04408 rad | 5.73° |
| 8 | 13/13 | 0 | 0.04408 rad | 5.73° |
| 9 | 13/13 | 0 | 0.04408 rad | 5.73° |
| 10 | 13/13 | 0 | 0.04408 rad | 5.73° |
| 11 | 13/13 | 0 | 0.04408 rad | 5.73° |
| 42 | 13/13 | 0 | 0.04408 rad | 5.73° |

原始结果位于 results/mozi_member2_reproduction/，没有只保留汇总表。六个种子在确定性的名义场景相同，在含随机扰动的压力场景中使用各自种子，全部满足 0 跌倒、平均 MAE、最差关节、高频抖动和目标加速度门限。

仓库中的 tracking_eval.py 明确没有实现赛题官方 normalized return；当前公开材料也没有提供官方评分器或标准答案。因此这里报告可复核的 tracking metrics 和上游 stress gate，不把自定义公式冒充官方 score。若主办方提供评分脚本，可直接对冻结权重和已保存轨迹追加计算。

未见动作仍沿用上一轮的真实结论：0/8 达标，约 0.20–0.24 rad，不能写成已经泛化成功。此次没有为了好看重复训练或改验收门限。

## 成员 3：MotrixSim 移植

新增 motrixlab_mozi.py，核心约束如下：

1. 关节顺序、默认姿态、动作缩放、限位、历史长度和参考窗口全部从冻结 ONNX 读取；
2. 启动时强制检查 mozi-supermimic-v1、19 joints、19 actions 和 944 维观测；
3. reset 写参考首帧，此后不再用参考姿态覆盖物理状态；
4. MotrixSim 读取根部/关节状态，ONNX 生成动作，HD1910M 电机方程生成控制，再由 MotrixSim 推进；
5. 视频从保存的 MotrixSim 实际 qpos 离屏渲染，不是参考动作动画。

1050 步结果：

| 指标 | 结果 |
|---|---:|
| 跌倒 | 0 |
| first fall | null |
| joint MAE | 0.05069 rad |
| joint MAE P95 | 0.09450 rad |
| 最低根部高度 | 0.18661 m |
| 仿真速度 | 约 12.6× realtime |

原始结果位于 results/mozi_member3_motrixsim/。演示视频为 media/mozi_motrixsim.mp4，SHA256 为 8b76251e4291bc540a0a346cab4017261e2d2eb89267285362149a33188ff1f6。

![MotrixSim start](../../media/mozi_motrixsim_start.png)

![MotrixSim middle](../../media/mozi_motrixsim_middle.png)

![MotrixSim end](../../media/mozi_motrixsim_end.png)

## 已知边界

当前 MotrixSim 后端暴露执行器控制，但不暴露每个 4 ms 子步的运行时 DOF friction 写入。因此移植使用 BAM 的已辨识静态零载荷摩擦，并把 24 ms 延迟映射到最接近的因果 50 Hz tick。该差异已经写入 JSON，不能据此宣称执行器动力学逐位等同。

这仍是 Sim2Sim，不是 Sim2Real。真机前还需要急停、通信超时、关节/速度/力矩限幅、站立准备和线下老师授权。

## 2026-12-27：未见动作泛化增强

在不把 `tiktok`、`tieshankao` 放入训练集的前提下，成员 2 对 9 段训练动作增加左右镜像和 1.15 倍速副本，形成 36 段训练清单。最终推荐候选使用 seed 19、17,000 iterations、2,048 environments；ONNX SHA256 为 `f534ee0a6947558d2d43925c20aed32517f619d7f0ea11f8e0fb1809542962c0`。

| 验收项 | 结果 |
|---|---:|
| 训练动作 | 9/9 成功，平均 joint RMSE 0.0662 rad |
| 压力门 | seeds 42、7–11 均 13/13，合计 78/78 |
| `tiktok` | 完整、未跌倒，joint MAE 0.1269 rad，未过 0.110 门槛 |
| `tieshankao` | 完整、未跌倒，joint MAE 0.1107 rad、最差关节 23.7°，略高于 0.110 rad / 22° 门槛 |

这比旧策略约 0.20–0.24 rad 的未见动作 MAE 明显改善，但严格结论仍是 0/2，不能写成“泛化成功”。加入 0.85 倍速形成的 54 段对照导致 `tiktok` 跌倒；seed 20 对照的未见 MAE 为 0.139 / 0.132，也弱于推荐候选。原始策略、清单、FK 增广报告、逐动作指标和压力结果位于 `results/mozi_member2_generalization/`。
