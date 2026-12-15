# Mozi GitHub 协作与进度汇报规则

## 去哪里看进度

仓库使用一个带 `dashboard:mozi` 标签的置顶进度 Issue。它汇总三条工作流的任务、开放 PR、已合并 PR、阻塞项和总体完成比例。

进度来源只有两个：

1. 带 `project:mozi` 标签并加入 Mozi milestone 的任务 Issue；
2. `mozi/` 开头的分支提交的 PR，或手工加上 `project:mozi` 标签的 PR。

提交 PR、合并 PR、关闭任务或调整标签后，GitHub Actions 会自动刷新进度 Issue。自动化启用前，也可以在 Actions 页面手工运行 **Update Mozi progress dashboard**。

## 每个人怎么工作

1. 从自己的主任务 Issue 拆出小任务，使用 **Mozi 任务卡**模板；
2. 创建 `mozi/...` 分支，并在任务 Issue 留言说明开始；
3. 提交 PR 时填写仓库 PR 模板，正文必须包含 `Closes #任务号`；
4. 给 PR 选择一个角色标签；自动化通常会根据分支名添加；
5. 把运行命令和实际结果放在 PR，不只发群截图；
6. PR 合并后关联 Issue 自动关闭，看板完成比例随之更新。

## 推荐分支名

```text
mozi/assets-具体任务          # 成员 1
mozi/training-具体任务        # 成员 2
mozi/sim2sim-具体任务         # 成员 3
mozi/integration-具体任务     # 公共集成
```

## 标签含义

| 标签 | 含义 |
|---|---|
| `project:mozi` | 属于 Mozi 项目，会进入自动汇总 |
| `role:assets` | 成员 1 的模型与资产工作 |
| `role:training` | 成员 2 的动作和训练工作 |
| `role:sim2sim` | 成员 3 的迁移与评测工作 |
| `status:blocked` | 当前依赖其他任务，需在 Issue 写清原因 |
| `status:review` | 结果已经产出，等待组员验收 |
| `dashboard:mozi` | 自动进度看板，不用于普通任务 |

## 什么叫有效进度

以下内容可以计入进度：

- 合并了带测试证据的 PR；
- 完成一个有明确判据的任务 Issue；
- 产出可复现训练、checkpoint、评测 JSON、视频或失败分析；
- 发现阻塞并给出日志、最小复现和需要的接口。

“看了代码”“正在研究”“窗口能打开”不能单独算完成。训练仍在运行时，汇报已完成步数、最新指标、日志位置和预计下一检查点。

## 组长怎么验收

组长每次只检查四件事：

1. PR 是否关联任务；
2. 完成判据是否真的满足；
3. 是否提供命令和原始证据；
4. 是否改动公共契约，且其他成员已经知道。

如果结果还不能复现，先保持 PR 开放或草稿，不要为了提高看板比例提前关闭任务。

