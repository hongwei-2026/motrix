# 成员 1：Mozi 模型、执行器与 MotrixSim 资产适配

## 你负责的事情是什么

你负责建立全组唯一可信的 Mozi 机器人模型。简单说，就是让同一个 Mozi V1.1 在 MuJoCo 和 MotrixSim 中具有一致的 19 个关节、质量参数、默认姿态、执行器和控制周期。后面训练和评测都依赖你的接口，因此你的首要目标不是做漂亮动作，而是让模型定义准确、稳定、可检查。

## 先学什么

1. [`mozi_rl` README](https://github.com/ZhibanpandaRobot/mozi_rl)：看 Quick start、目录结构和模型版本；
2. [模型与策略契约](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/model/README.md)：重点理解 `qpos`、`qvel`、19 个 action 的顺序和 `policy_dt=0.02`；
3. [MuJoCo XML Reference](https://mujoco.readthedocs.io/en/stable/XMLreference.html)：重点看 `body`、`joint`、`geom`、`actuator`、`sensor`；
4. [MotrixLab 仓库](https://github.com/Motphys/MotrixLab)：找到机器人资产和 DirectEnv 的加载方式；
5. [Mozi Safety Guide](https://github.com/ZhibanpandaRobot/mozi_rl/blob/main/docs/en/safety.md)：理解关节限位、动作限幅和真机风险。

看完以后，你应该能解释：为什么关节名字相同仍可能方向相反；为什么执行器的 gear、控制范围和 PD 参数不能漏；为什么 50 Hz 策略不能被随意按 200 Hz 直接调用。

## 具体任务

### 1. 固定上游版本

- 记录 `mozi_rl` 的 Git commit；
- 确认模型 ID 是 `moziv1.1-1128`；
- 记录 XML、mesh、执行器参数的来源和许可证；
- 不要把无权再分发的资产直接复制进公开仓库，改用下载脚本和哈希。

### 2. 导出机器人契约

填写 [MOZI_CONTRACT.md](MOZI_CONTRACT.md)，并生成机器可读文件：

```text
configs/mozi/joint_order.yaml
configs/mozi/actuator_config.json
configs/mozi/model_manifest.json
```

至少写清每个关节的名字、父子 body、轴、正方向、角度范围、默认角、动作缩放、执行器类型和最大输出。

### 3. 做 MuJoCo 自检

执行官方预检：

```bash
python -m rl.scripts.doctor
python -m pytest -q rl/tasks/walk/tests/test_contract.py
```

然后做三个小测试：零动作站立、每个关节依次给小幅正负动作、从默认姿态运行 10 秒。保存日志，不只保存截图。

### 4. 接入 MotrixSim

- 保持 body 层级、惯量、碰撞体和执行器含义一致；
- 写明确的 MuJoCo → MotrixSim 关节映射；
- 确认四元数顺序、坐标系、重力方向和长度单位；
- 输出 MotrixSim 中的模型清单和逐关节自检结果；
- 如果 MotrixSim 不支持某项 XML 写法，在说明中记录等价替代，不要静默删除。

## 你的成功标准

- `doctor` 返回 19 DoF、19 action、0.02 s policy dt，契约测试通过；
- 两个引擎都能加载模型，无 missing joint、missing sensor、NaN 或 panic；
- 零动作或默认控制下站立测试可重复；如果模型本身不能被动站立，要明确使用的控制器；
- 19 个关节逐一测试，两个引擎中的正方向一致；
- 成员 2 能直接读取你的 joint order 做重定向，成员 3 能直接读取同一文件做 Sim2Sim；
- PR 中附带命令、日志、模型截图和已知差异。

## 需要交给成员 2 的东西

```text
joint_order.yaml
关节限位和默认姿态
训练使用的动作缩放
MuJoCo 模型版本与 commit
执行器参数
```

## 需要交给成员 3 的东西

```text
MuJoCo ↔ MotrixSim joint map
坐标系和四元数约定
control_dt / simulation_dt
模型资产加载入口
两个引擎的已知差异
```

## 不属于你的主任务

你不需要另写一套 SuperMimic 训练器，也不要为追求某个动作成功而私自修改奖励。发现训练失败时，先判断是否为模型事实错误；如果只是策略能力不足，把证据交给成员 2。模型参数一旦改动，要更新版本号并通知另外两人重新评测。

## PR 检查清单

- [ ] 上游 commit、许可证和 SHA256 已记录
- [ ] 19 关节顺序唯一且机器可读
- [ ] 默认姿态、限位、动作缩放、执行器参数齐全
- [ ] MuJoCo 自检通过
- [ ] MotrixSim 加载与逐关节测试通过
- [ ] 两个引擎差异有文字记录
- [ ] 更新了 `MOZI_CONTRACT.md`

