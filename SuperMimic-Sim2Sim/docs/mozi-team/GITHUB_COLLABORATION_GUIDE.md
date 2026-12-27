# GitHub 协作操作指南：从接任务到合并 PR

这份文档给第一次用 GitHub 协作的组员。你不需要一开始就会 Git 的所有命令，只要按下面的顺序做，每次工作都会留下清楚的进度和证据。

## 先理解 GitHub 上的四种东西

- **任务 Issue**：说明要做什么、完成标准是什么。一个具体任务对应一个 Issue。
- **分支 Branch**：你实际写代码、配置或文档的地方。每个人使用自己的 `mozi/...` 分支。
- **Pull Request（PR）**：把分支上的结果交给组员检查。PR 不是“我开始做了”的通知，而是“这部分已经可以检查和合并”的交付单。
- **里程碑 Milestone**：把多个 Issue 放到同一个阶段，自动统计完成比例。本项目的里程碑叫 `Mozi SuperMimic & Sim2Sim`。

项目总进度在仓库的 **[Mozi 项目协作与实时进度看板](https://github.com/hongwei-2026/motrix/issues)** 中查看。任务 Issue 和 PR 的状态变化会自动更新汇总。

## 第一步：领取一个任务

不要直接在群里说“我来做模型”。先打开 Mozi 进度看板，找到自己负责的角色：

- `role:assets`：成员 1，Mozi 模型、执行器、XML 和 MotrixSim 资产；
- `role:training`：成员 2，动作重定向、数据、SuperMimic 训练；
- `role:sim2sim`：成员 3，MotrixSim、Sim2Sim、评测、视频和报告。

如果没有对应任务，点击 **New issue → Mozi 任务卡**。标题写成：

```text
[Mozi] 成员2：完成 hiphop_demo 动作重定向
```

任务描述必须写清：输入是什么、要产生什么文件、怎样算完成、依赖哪个成员。不要建立“研究一下”“继续优化”这种无法验收的任务。

创建后，把任务加入 `Mozi SuperMimic & Sim2Sim` 里程碑，选择角色标签，并在任务下面留言：

```text
我负责这个任务，计划分支为 mozi/training-hiphop-retarget。
开始前依赖：成员1的 Mozi 契约 v0。
预计先交付：一段动作的重定向回放和配置文件。
```

## 第二步：建立自己的分支

在仓库首页点击 **Code → Codespaces** 或用本地 Git。推荐命名：

```text
mozi/assets-joint-contract       # 成员1
mozi/training-motion-retarget    # 成员2
mozi/sim2sim-eval-baseline       # 成员3
```

如果用命令行：

```bash
git clone https://github.com/hongwei-2026/motrix.git
cd motrix
git switch codex/supermimic-sim2sim
git switch -c mozi/training-motion-retarget
```

不要直接在 `main` 上改，也不要几个人共用一个工作分支。一个分支最好只完成一个相互关联的任务。

## 第三步：工作过程中如何汇报

工作还没完成时，不要急着开一个“假完成”的 PR。使用 **New issue → Mozi 进度或阻塞汇报**，或者在自己的任务 Issue 下留言：

```text
状态：进行中
已完成：doctor 通过，导出了 19 关节顺序文件。
证据：日志链接 / 文件链接 / commit SHA
下一步：完成 MotrixSim 单关节正负方向测试。
阻塞：等待成员1确认四元数顺序。
需要协助：请成员1在 MOZI_CONTRACT.md 确认 qpos 顺序。
```

如果卡住，给任务加 `status:blocked`，写清楚“缺什么、谁能提供、已经尝试过什么”。不要只写“有问题”。

训练运行中也要报告实际数值，例如：

```text
训练步数：1,200,000 / 4,000,000
最新回报：0.63
失败动作：jump_03，第 812 步倾斜越限
日志：results/mozi/train_seed11.csv
下一检查点：完成验证集评测后提交 PR
```

## 第四步：什么时候应该提 PR

满足下面条件再提 PR：

1. 任务的完成判据已经实际检查过；
2. 代码、配置、文档和结果文件已经整理；
3. 至少有一条别人可以复制的运行命令；
4. PR 能说明成功、失败和还未解决的问题；
5. 如果改了公共契约，`MOZI_CONTRACT.md` 已同步更新。

如果还在试验，先提 **Draft PR**，标题开头加 `[Mozi]`，这样大家可以尽早看方向，但不要把 Draft 当成完成。

## 第五步：PR 正文必须写什么

仓库已经提供 PR 模板。正文至少完成以下内容：

### 1. 结果是什么

不要写“修改了训练代码”。要写成：

```text
将 Mozi V1.1 的 19 关节动作映射接入重定向脚本，生成 hiphop_demo 的 50 Hz 参考轨迹。
```

### 2. 关联哪个任务

写：

```text
Closes #12
```

PR 合并后，GitHub 会自动关闭任务 Issue，进度看板也会更新。一个 PR 如果包含多个任务，拆成多个 PR，或者明确列出每个关联 Issue。

### 3. 怎么验证

把真实执行的命令和结果写进去：

```text
运行命令：
python -m rl.scripts.doctor --require-bam
python tools/sim2sim.py --policy rl/runs/hiphop_demo/latest/policy.json --stress

实际结果：
doctor 通过；13 个 stress 场景完成 13 个；关节 RMSE 0.18 rad。

环境：
Ubuntu 22.04，Python 3.12，GPU 型号，mozi_rl commit。
```

如果失败，也要写实际结果，不能删掉失败记录：

```text
实际结果：8/13 完成；jump_03 在第 812 步倾斜越限；其余回合完整。
```

### 4. 交付证据在哪里

写出具体路径或链接：

```text
结果 JSON：results/mozi/sim2sim_seed11.json
训练曲线：results/mozi/train_curve.png
视频：GitHub Release 的 mozi_baseline.mp4
权重：policy.onnx，SHA256=...
```

不要只贴一张截图。截图可以辅助说明，JSON、日志和命令才是验收依据。

### 5. 是否影响其他成员

以下任何变化都必须在 PR 里明确写出：

- 关节顺序或正方向；
- 观测、动作维度或排列；
- 默认姿态和动作缩放；
- 执行器、物理频率或控制频率；
- checkpoint 输入输出；
- 终止条件和成功判据。

如果改了这些内容，必须更新 `MOZI_CONTRACT.md`，并要求成员 1、2、3 都重新确认。旧 checkpoint 默认视为需要重新验证。

## 第六步：如何提 PR

命令行方式：

```bash
git status
git add <你的文件>
git commit -m "mozi: describe the concrete change"
git push -u origin mozi/training-motion-retarget
gh pr create --draft --base codex/supermimic-sim2sim \
  --title "[Mozi] Add motion retargeting contract" \
  --body-file pr_body.md
```

也可以在 GitHub 网页上点击 **Compare & pull request**。目标分支目前是 `codex/supermimic-sim2sim`；后续正式集成时由组长合并到 `integration/mozi-supermimic`，再进入主分支。

提 PR 后检查：

- 是否自动或手动添加了 `project:mozi`；
- 是否选择 `role:assets`、`role:training` 或 `role:sim2sim`；
- 是否关联了正确的 Issue；
- 是否仍是 Draft；
- 是否写了可复制的验证命令和真实结果。

## 第七步：如何处理 Review 意见

收到修改意见后，不要删除原来的验证结果。直接在同一个分支修改，再推送：

```bash
git add <修改后的文件>
git commit -m "mozi: address review comments"
git push
```

在 PR 对应评论下回复：

```text
已按建议修改。新增测试：...
重新运行结果：...
对应 commit：abc1234
```

如果不同意意见，用实验数据说明原因，不要只回复“我觉得可以”。

## 三位成员互相验收什么

### 成员 1验收成员 2

- 训练读取的是冻结的 Mozi 模型和关节顺序；
- 动作没有偷偷换成另一套构型；
- checkpoint 与契约版本绑定。

### 成员 2验收成员 3

- MotrixSim 使用了同一个 checkpoint 和测试动作；
- 观测和动作没有截断、补零或改变归一化；
- Sim2Sim 分数与失败动作可复现。

### 成员 3验收成员 1

- MotrixSim 模型不是“看起来像 Mozi”而是参数有来源；
- 19 个关节方向、限位和执行器逐项测试通过；
- 模型版本和许可证记录完整。

## 什么时候可以合并

PR 满足以下条件才合并：

- 至少一位其他成员完成代码或结果复核；
- 任务完成判据逐项打勾；
- 自动检查通过；
- 结果文件能从命令重现；
- 未把失败、未完成评测或未验证真机结果写成成功；
- 如果改公共接口，三人都确认契约版本。

## 最后提醒

本项目的目标是留下可复现的 Mozi Sim2Sim 工作链路，不是把 GitHub 的完成数量刷高。一个清楚的失败 PR，比一个没有命令、没有数据、只说“已经跑通”的成功 PR 更有价值。

