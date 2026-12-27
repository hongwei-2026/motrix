# Mozi MotrixSim 复现

motrixlab_mozi.py 把冻结的 mozi-supermimic-v1 ONNX 策略接入 MotrixLab DirectEnv 和原生 MotrixSim。脚本从 ONNX 元数据读取 19 个关节顺序、默认姿态、动作缩放、关节限位、历史观测与参考动作，不允许补零、截断或静默重排。

## 依赖

- mozi_rl 固定提交：db66e771ed8fef0f0d43f0baf0d59b09a45539a8
- MotrixLab 固定提交：b59ac406dff4a9ee02b601ef98f994322fac02ae
- motrixsim-core===1.0.1.dev143439+nightly
- MuJoCo 3.10、ONNX Runtime、MotrixLab 的 motrix_env_core 与 motrix_env_motrixsim
- 离屏录像需要 Linux 的 libegl1

## 运行

在已经安装上述依赖的环境中：

~~~bash
cd SuperMimic-Sim2Sim
PYTHON=/path/to/mozi_rl/.venv/bin/python \
  bash mozi_member3_tools/run_motrixsim.sh \
  /path/to/run/policy.json \
  /path/to/mozi_rl \
  outputs/mozi_motrixsim \
  1050
~~~

输出包括 motrixsim_report.json、真实物理状态轨迹 motrixsim_trajectory.npz、MP4 和三个关键帧。策略只在 reset 时写入参考首帧；之后的画面全部由 ONNX、执行器控制和 MotrixSim 物理推进。

当前 MotrixSim 写接口不能在每个 4 ms 子步动态修改 DOF friction，因此实现使用 BAM 已辨识的静态零载荷摩擦，并把 24 ms 延迟映射到最接近的因果 50 Hz 控制 tick。报告中保留了这项差异，不能把它隐藏成“完全相同的执行器”。
