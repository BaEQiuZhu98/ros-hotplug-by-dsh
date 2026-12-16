# BiAdapt

BiAdapt 是双臂移动机器人在 Gazebo Sim 中的阶段 4/5 工程底座。当前可运行的能力是固定示教序列、MoveIt2 规划、技能 action、编排执行器、运行 ID 和 A/B 档 rosbag 归档。阶段 5 的感知、真实导航、接触判据与生产安全准入尚未完成。

## 架构

运行链路：

```text
Gazebo Sim
  -> ros_gz_bridge（时钟、激光、RGB-D）
  -> controller_manager / ros2_control
  -> biadapt_move_group（7 个技能 action server）
  -> biadapt_orchestrator
       registry：技能契约、/skill_set、/config_skill
       executor：/execute_skill_sequence
       planner：/plan_and_execute（LLM，独立入口）
  -> MoveIt2 / 控制器
```

技能 action 在正式模式下放在 `/biadapt_internal` 私有命名空间；executor 和 planner 通过该前缀调用技能。调试模式用 `--profile debug` 显式使用空前缀，技能直接暴露在根命名空间。真值不桥接到运行时；`gazebo.launch.py` 只桥接 `/clock`、`/scan` 和 RGB-D 相机话题。

## 目录

- `biadapt_ws/src/biadapt_skill`：技能、序列、规划 action 和消息定义。
- `biadapt_ws/src/biadapt_move_group`：C++ 技能 action server，基于 MoveIt2。
- `biadapt_ws/src/biadapt_orchestrator`：注册表、执行器、规划器、LLM 客户端和单元测试。
- `biadapt_ws/src/biadapt_description`：机器人/世界模型、控制器配置和启动入口。
- `biadapt_ws/src/biadapt_moveit_config`：MoveIt2 配置。
- `scripts/stage4_run.py`：固定示教序列的一键运行与归档入口。
- `tests/`：不依赖 Gazebo 的静态检查（真值隔离、文档约束）。
- `doc/stage/`：阶段 5 协议、阈值、测试矩阵和发布清单。

## 依赖

本轮验证环境：

| 组件 | 版本 |
|---|---|
| ROS 2 | Jazzy |
| Gazebo Sim | 8.15.0 |
| MoveIt2 | 2.12.4 |
| OpenCV | 4.6.0 |
| Python | 3.12.3 |
| 架构 | x86_64 |

依赖锁定和完整版本见 `doc/stage/STAGE5-RELEASE-MANIFEST.md`。

## 构建

```bash
cd /home/my-project/06-oneDay
source /opt/ros/jazzy/setup.bash
cd biadapt_ws
colcon build --packages-select \
  biadapt_skill biadapt_description biadapt_moveit_config \
  biadapt_move_group biadapt_orchestrator
source install/setup.bash
```

在受限环境中可设置本地 `ROS_HOME`、`ROS_LOG_DIR` 和 `CCACHE_DISABLE=1`；正常会话不需要。

## 启动

固定示教基线的一键入口：

```bash
cd /home/my-project/06-oneDay
source /opt/ros/jazzy/setup.bash
source biadapt_ws/install/setup.bash
python3 scripts/stage4_run.py --tier B
```

脚本生成 `run_id`，先做文件与残留节点预检，再启动 Gazebo、MoveIt2、自定义 move_group、registry 和 executor，录制 A/B 档 rosbag，发送 `/execute_skill_sequence` 固定序列，并把结果写入 `.myfile/Archive/<run_id>/`。`--tier A` 只录 A 档；`--profile debug` 显式使用调试公开前缀；`--no-gazebo` 用于部件级接口检查。运行失败、无效和基础设施错误分别写入 `failure.json`、`invalid.json` 和 `infrastructure.json`；退出码分别为 1、2、3。

批量入口用 `--repeat N`，每次运行独立启动运行栈、生成独立 `run_id`、目录和 bag。

LLM 顶层入口是 `/plan_and_execute`。规划器需要 `DEEPSEEK_API_KEY`，仓库不保存 key；规划响应及 token 元数据写为 `LLM_METADATA` 日志。固定基线不调用 LLM。

```bash
ros2 action send_goal /plan_and_execute biadapt_skill/action/PlanAndExecute \
  "{instruction: '把方块拿起来', run_id: 'manual-run'}"
```

该入口要求以 `run_planner:=true` 启动并且设置 `DEEPSEEK_API_KEY`；上一节的命令用于固定基线，关闭了 planner。

单独启动运行栈：

```bash
ros2 launch biadapt_description run.launch.py \
  run_id:=manual-run \
  skill_internal_prefix:=/biadapt_internal \
  run_planner:=false
```

## 归档

归档根目录是 `.myfile/Archive`。每次运行一个目录：

```text
.myfile/Archive/<run_id>/
  manifest.yaml
  params.yaml
  env.txt
  git.txt
  data_sources.yaml
  results.json
  preflight.yaml
  failure.json（动作失败时）
  invalid.json（预检、超时或真值检查失败时）
  infrastructure.json（启动或运行环境错误时）
  perf.json
  contact.jsonl
  bag/
  logs/
  params/
  truth_eval/
```

`run_id` 同时出现在启动参数、executor 反馈/结果、技能反馈/结果和归档目录中。`/biadapt_internal` 前缀、A/B 录制和归档入口共同构成正式运行边界。

## 测试

```bash
cd /home/my-project/06-oneDay/biadapt_ws/src/biadapt_orchestrator
source /opt/ros/jazzy/setup.bash
source /home/my-project/06-oneDay/biadapt_ws/install/setup.bash
python3 -m pytest -q test/
```

CI 等价检查：

```bash
cd /home/my-project/06-oneDay
python3 -m unittest discover -s tests -p "test_*.py"
python3 scripts/check_agent_docs.py
```

当前纯逻辑测试覆盖契约加载、参数校验、规划校验、执行器序列、LLM mock/元数据、运行元数据和真值隔离静态检查；接口 action/msg 的 ID 字段契约测试位于 `biadapt_skill/test/test_action_metadata.py`。完整测试矩阵见 `doc/stage/STAGE5-TEST-MATRIX.md`。

## 当前能力与限制

- 固定示教序列在单次 A/B 录制下完成过 8 步；5.1 的 C 档曾在 `closeGripper` 失败，5.2A 批量 A 档中一次在 `openGripper` 超时，说明固定基线的接触等待仍有波动。接触判据仍未按 D49 实现。
- 感知检测器、真实导航、单臂技能、回退与故障注入尚未实现；5.5 的检测延迟记录为缺失，不伪造数值。
- 规划器需要外部 LLM key；CI 使用固定响应 mock，不访问网络。
- 运行时没有真值订阅；启动时打印 bridge 数据源，静态检查拒绝运行时 launch 桥接 Gazebo 位姿、接触或 `ground_truth` 话题，运行时节点订阅检查会拦截真值订阅。独立真值评测入口和 5.5/5.10 真值采集尚未完成。
- 5.2A 的正式模式仍会暴露 MoveIt2 的 `/move_action` 和 `/world_state`；技能 action、`/skill_set`、`/config_skill` 已完成私有化。该入口收敛和调试审计由 5.3 按 D67 承接。
- 归档支持 A/B 固定基线和批量入口；每次运行以新启动的运行栈作为重置，运行前检查必需文件和残留运行时节点；C 档持续压缩未实现，C 档只允许调试使用。
- 纯仿真边界：全部运行在 Gazebo Sim 中，不连接真机；结果不可外推到真机。
- 单用户本地边界：无访问控制、无身份认证、无硬件急停、无产线安全认证、无实时保障。

阶段状态见 `doc/TASKS.md`；5.2A 已通过，下一步为 5.3。
