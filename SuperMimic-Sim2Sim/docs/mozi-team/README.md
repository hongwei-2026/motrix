# Mozi SuperMimic 项目总说明与三人协作手册

> 这份文档是给第一次接触项目的组员看的。先读完本页，再打开自己负责的成员文档。当前仓库里的 G1 成果是技术基线，不是新版赛道一的最终交付。

## 一句话说明我们要做什么

我们要让 **Mozi V1.1（19 个可控关节）** 学会跟踪一组人体动作，并把在训练引擎中得到的策略迁移到 MotrixLab / MotrixSim 中复现。最后需要用统一指标回答三个问题：动作跟得准不准、机器人稳不稳定、换一个仿真引擎后性能掉了多少。项目还要为后续线下真机调试留下明确、安全的接口。

这次不是“把 G1 的 XML 换成 Mozi XML”这么简单。机器人换型以后，关节数量、关节顺序、默认姿态、执行器参数、观测、动作缩放、碰撞体和控制频率都会变化，训练策略也必须使用 Mozi 的完整契约重新生成。

## 老师最新要求到底是什么意思

最新版赛道一把任务写得很明确：

1. 从开源 [`mozi_rl`](https://github.com/ZhibanpandaRobot/mozi_rl) 取得 Mozi 19 关节模型与执行器参数；
2. 将参考动作重定向到 Mozi，并同步导入 MotrixLab / MotrixSim；
3. 跑通“动作准备 → SuperMimic 训练 → checkpoint 导出”的完整流程；
4. 评测参考动作和训练中未见过的动作，记录跟踪精度、稳定性、泛化和典型失败；
5. 把训练好的策略从 MuJoCo 侧迁移到 MotrixSim，核对两个引擎中的关节、观测、动作、执行器和频率；
6. 对迁移前后做同条件比较，并针对差异进行微调；
7. 如果参加线下工作坊，再把通过仿真预检的策略接入真机，完成 Sim2Real 调试。

因此，本项目的正式目标是 **Mozi 全流程训练和 Sim2Sim**。线下真机调试属于后续阶段；没有真机数据时必须诚实写成“待验证”，不能把仿真结果说成真机成功。

## 当前已经完成了什么

仓库目前完成的是 G1 技术基线：

- 已恢复 G1 SuperMimic 的观测与策略接口；
- 已在 MotrixSim 中完成跨引擎回放、评测、噪声测试和离屏 3D 录像；
- 固定批量配置无噪声为 40/40；三组观测噪声为 40/40、39/40、39/40；
- 无噪声归一化回报为 0.797739；按所有时间步加权，关节角 RMSE 为 0.1501 rad，根部位置 RMSE 为 1.9643 m；
- 已有自动验收、失败记录、完整 JSON、复现脚本、视频和截图。

这些结果证明我们已经掌握了“策略契约对齐、跨引擎评测和证据留存”的方法，可以复用代码结构。但这些数字来自 G1 和现有 LAFAN1 重定向动作，**不能当成 Mozi 的成绩，也不能直接称作 Bones seed 的成绩**。动作数据来源需要成员 2 在 Mozi 阶段重新核实并记录。

[![现有 G1 基线截图，点击播放 36 秒视频](https://github.com/hongwei-2026/motrix/releases/download/supermimic-sim2sim-v2-preview/fixed_batch40_mid.png)](https://github.com/hongwei-2026/motrix/releases/download/supermimic-sim2sim-v2-preview/fixed_batch40_full_preview.mp4)

上图是现有 G1 基线截图，点击图片可播放 36 秒 1080p 视频。另有一段 [长跳跃与起身视频](https://github.com/hongwei-2026/motrix/releases/download/supermimic-sim2sim-v2-preview/fixed_batch40_jumps_getup.mp4)。这些材料用于说明评测和录像链路已经跑通，不作为 Mozi 的训练结果。

## 最终要交付什么

项目完成时，仓库里至少应有这些内容：

```text
SuperMimic-Sim2Sim/
├── assets/mozi/                 # Mozi XML、mesh 引用和资产说明
├── configs/mozi/                # 统一机器人、训练、评测配置
├── data/mozi/                   # 数据清单与重定向配置，不提交无授权大文件
├── checkpoints/mozi/            # checkpoint 下载说明、哈希或小型权重
├── motrixsim/mozi/              # MotrixSim 环境与映射
├── results/mozi/                # 原始 JSON/CSV、对比表和失败记录
├── media/mozi/                  # 3D 视频和截图
└── docs/mozi-team/              # 本协作文档、契约与复现说明
```

最终报告必须包含：模型与数据来源、训练配置、随机种子、checkpoint 哈希、MuJoCo 和 MotrixSim 的同动作对比、未见动作测试、典型失败、复现命令以及每位成员的 GitHub PR。

## 怎样才算成功

### A. 模型和接口成功

- `python -m rl.scripts.doctor` 报告 `model_id=moziv1.1-1128`、`dof=19`、`action_dof=19`、`policy_dt=0.02`；
- Mozi 能在 MuJoCo 和 MotrixSim 中从同一默认姿态稳定初始化；
- 19 个关节逐个驱动时方向一致、无越界、无 NaN；
- 两个引擎的关节顺序、单位和控制频率都有机器可读映射。

### B. 训练成功

- 至少一段动作从原始数据完成重定向、训练和 checkpoint 导出；
- 随后扩展到约定的训练动作集合，并保留一组未见动作；
- 从空目录按 README 命令可以重新得到可加载的 `policy.onnx` 和 `policy.json`；
- 训练曲线、最终权重哈希、配置和失败日志完整保存。

### C. 评测成功

不能只用“视频看起来不错”作为结论。每次完整评测至少记录：

| 指标 | 单位 | 回答的问题 |
|---|---:|---|
| 完整动作成功率 | % | 有多少动作没有提前跌倒或数值失败 |
| 关节角 RMSE | rad | 关节姿态跟参考差多少 |
| 根部位置 RMSE | m | 身体整体位置漂移多少 |
| 根部朝向误差 | deg 或 rad | 身体方向跟参考差多少 |
| 归一化跟踪回报 | 0–1 或原定义范围 | 综合跟踪 score |
| 失败时间与原因 | step + 文本 | 为什么失败，是否可复现 |

老师问的“跟踪精度 score”可能指官方任务回报，也可能指一组误差指标。为避免答非所问，我们同时提供 **官方 score + RMSE + 成功率**，并在报告里写清公式、样本数和统计方式。任何 score 都不能直接改写为“准确率百分比”。

### D. Sim2Sim 成功

- 同一个 checkpoint、同一批动作分别在 MuJoCo 和 MotrixSim 运行；
- 两边都从动作首帧完整评测，不允许用短片段代替整段；
- 输出同格式指标，列出迁移前后差值；
- 没有 incomplete、NaN 或偷偷填零的观测；
- 至少导出一个成功动作和一个典型失败的 3D 视频。

## 三个人怎么分工

| 成员 | 主责 | 最重要的交付 | 依赖谁 | 不要重复做什么 |
|---|---|---|---|---|
| 成员 1 | Mozi 模型、执行器、MotrixSim 资产 | 统一 XML、19 关节映射、模型自检 | 无，最先提供契约草案 | 不训练自己的另一套关节顺序 |
| 成员 2 | 动作重定向、数据划分、SuperMimic 全量训练 | 可复现训练命令、checkpoint、精度指标 | 依赖成员 1 的关节契约 | 不另建 MotrixSim 模型 |
| 成员 3 | Sim2Sim、鲁棒性评测、视频和集成报告 | 双引擎对比、噪声测试、最终演示 | 依赖成员 1 契约和成员 2 权重 | 不改训练定义来迁就评测 |

详细任务：

- [成员 1：Mozi 模型与资产适配](member-1-assets.md)
- [成员 2：动作重定向与 SuperMimic 训练](member-2-training.md)
- [成员 3：MotrixSim、Sim2Sim 与评测集成](member-3-sim2sim.md)
- [全员共同维护：Mozi 接口契约](MOZI_CONTRACT.md)

## 协作节奏和交接点

### 第 0 阶段：先冻结契约

成员 1 提交 `MOZI_CONTRACT.md` 第一版；三个人一起确认关节顺序、单位、默认姿态、动作范围和频率。成员 2、3 可以提前搭框架，但不能在契约未确认时写死自己的关节表。

### 第 1 阶段：并行做最小闭环

- 成员 1：两个引擎都能加载并站立 10 秒；
- 成员 2：一段简单动作完成重定向并跑出短训练；
- 成员 3：用假动作或零动作验证评测、结果 JSON 和录像管线。

### 第 2 阶段：完整训练和双引擎评测

成员 2 交付冻结 checkpoint 后，成员 3 才开始正式 Sim2Sim 基准。成员 1 只修模型事实错误，不为了某个失败动作随意改变执行器参数；任何参数变化都必须产生新配置版本。

### 第 3 阶段：联合复现

由没有写该模块的人按 README 从空目录复现。最终 PR 必须能回答“用了什么、怎么跑、跑出了什么、哪里仍失败”。

## Git 和文件协作规则

建议分支：

```text
mozi/assets-contract
mozi/retarget-training
mozi/sim2sim-evaluation
integration/mozi-supermimic
```

每个人通过 PR 合并，不直接在群里传“最终版.py”。大权重和动作数据不要直接提交进 Git：提交下载地址、许可证说明、SHA256 和生成脚本。每个 PR 写明测试命令和实际结果；失败实验也保留简短记录，避免其他人重复踩坑。

## 全员先看这些资料

按顺序学习，不需要一次看完全部源码：

1. [`mozi_rl` 项目首页](https://github.com/ZhibanpandaRobot/mozi_rl)：先理解目录、19 关节模型和推荐入口；
2. [Mozi 模型与策略契约](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/model/README.md)：重点看关节顺序、模型版本、控制周期和导出格式；
3. [Mozi SuperMimic / Dance 任务](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/tasks/dance.md)：重点看动作重定向、训练、导出和验证；
4. [Mozi 工具说明](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/tools.md)：了解 `doctor`、`motion_retarget.py`、`train_supermimic.py` 和 `sim2sim.py`；
5. [Mozi 安全说明](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/safety.md)：以后接真机前必须读；
6. [Uni-SuperMimic](https://github.com/Motphys/Uni-SuperMimic)：理解当前 G1 基线从哪里来；
7. [MotrixLab](https://github.com/Motphys/MotrixLab)：理解 DirectEnv 和 MotrixSim 的任务组织方式；
8. [MuJoCo XML Reference](https://mujoco.readthedocs.io/en/stable/XMLreference.html)：遇到 body、joint、actuator、sensor 定义时查；
9. [GitHub Pull Request 入门](https://docs.github.com/zh/pull-requests/collaborating-with-pull-requests/getting-started/about-pull-requests)：每个人的贡献要通过提交和 PR 留痕。

## 组长每周检查的问题

1. 这周产生了什么可复现文件，而不是只口头说“跑起来了”？
2. 当前 checkpoint 对应哪份契约和配置？
3. 指标是完整动作、多少样本、什么随机种子？
4. 有哪些失败，是否记录了失败动作和时间点？
5. 下一个人能否只看文档接着做？

只要这五个问题每周都能回答清楚，三个人就不会做重，也不会到最后才发现各自使用了不同的 Mozi 模型。

