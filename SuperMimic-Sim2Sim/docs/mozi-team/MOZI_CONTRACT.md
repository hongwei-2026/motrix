# Mozi 项目接口契约

> 状态：待成员 1 根据实际 `mozi_rl` commit 填写，三人共同评审。未填写或未确认的字段不得靠猜测进入正式训练和评测。

## 版本身份

| 字段 | 值 |
|---|---|
| `mozi_rl` 仓库 | <https://github.com/ZhibanpandaRobot/mozi_rl> |
| Git commit | `TODO` |
| 模型 ID | `moziv1.1-1128`（运行 doctor 后确认） |
| 机器人 DoF | 19 |
| Action DoF | 19 |
| Policy dt | 0.02 s（运行 doctor 后确认） |
| MuJoCo 版本 | `TODO` |
| MotrixLab / MotrixSim 版本 | `TODO` |
| 契约版本 | `mozi-contract-v0-draft` |

## 坐标系和单位

| 项目 | MuJoCo | MotrixSim | 转换 |
|---|---|---|---|
| 长度单位 | `TODO` | `TODO` | `TODO` |
| 角度单位 | `TODO` | `TODO` | `TODO` |
| 世界 up 轴 | `TODO` | `TODO` | `TODO` |
| 机器人 forward 轴 | `TODO` | `TODO` | `TODO` |
| 四元数顺序 | `TODO` | `TODO` | `TODO` |
| 角速度所在坐标系 | `TODO` | `TODO` | `TODO` |

## 19 关节顺序

下面的名字和顺序必须从固定 commit 的模型自动导出后填写，不能照印象手写。

| Action index | MuJoCo joint | MotrixSim joint | Axis | Positive direction | Limit | Default q | Action scale |
|---:|---|---|---|---|---|---:|---:|
| 0 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 1 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 2 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 3 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 4 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 5 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 6 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 7 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 8 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 9 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 10 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 11 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 12 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 13 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 14 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 15 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 16 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 17 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |
| 18 | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` | `TODO` |

## 执行器与控制

| 字段 | 值 | 来源 |
|---|---|---|
| 执行器型号 / profile | `TODO` | `TODO` |
| 控制模式（position/torque 等） | `TODO` | `TODO` |
| PD 参数 | `TODO` | `TODO` |
| 力矩或控制限幅 | `TODO` | `TODO` |
| 物理仿真 dt | `TODO` | `TODO` |
| 每个 policy step 的 physics steps | `TODO` | `TODO` |
| 通信或动作延迟模型 | `TODO` | `TODO` |

## 观测契约

| 范围 | 维度 | 排列和坐标系 | 归一化 / clip |
|---|---:|---|---|
| Root 状态 | `TODO` | `TODO` | `TODO` |
| Joint position | `TODO` | `TODO` | `TODO` |
| Joint velocity | `TODO` | `TODO` | `TODO` |
| IMU / gravity | `TODO` | `TODO` | `TODO` |
| Previous action | `TODO` | `TODO` | `TODO` |
| Reference / goal | `TODO` | `TODO` | `TODO` |
| History | `TODO` | `TODO` | `TODO` |
| 总维度 | `TODO` | - | - |

严禁为了让 checkpoint 加载而补未经训练的零值。若某个传感器在 MotrixSim 中不存在，要修模型或重新训练，并在契约版本中体现。

## 动作契约

```text
policy output shape: TODO
output activation/range: TODO
target conversion formula: TODO
joint limit handling: TODO
rate/torque limiting: TODO
```

## Reset、终止和成功判据

```text
reset pose: TODO
root height limits: TODO
orientation/tilt limits: TODO
joint or contact safety limits: TODO
NaN/Inf handling: immediate failure
完整动作定义: 从参考动作首帧运行至 expected_steps
成功定义: TODO（需与两个引擎一致）
```

## Checkpoint 身份

每个 checkpoint 必须附带：

```text
checkpoint_sha256
contract_version
robot_model_commit
training_config_hash
motion_manifest_hash
observation_dim
action_dim
inference_precision
```

## 契约变更规则

关节顺序、坐标系、观测排列、动作缩放、默认姿态、执行器或控制频率任一变化，都必须：

1. 提升契约版本；
2. 说明变更原因；
3. 判断旧 checkpoint 是否兼容；
4. 重新运行模型自检和完整评测；
5. 通知另外两名成员。

## 三人签字确认

| 角色 | 姓名 | Commit / PR | 日期 | 确认内容 |
|---|---|---|---|---|
| 模型与资产 | `TODO` | `TODO` | `TODO` | 模型、关节、执行器 |
| 动作与训练 | `TODO` | `TODO` | `TODO` | 观测、动作、训练兼容 |
| Sim2Sim 与评测 | `TODO` | `TODO` | `TODO` | 两引擎映射与验收 |

