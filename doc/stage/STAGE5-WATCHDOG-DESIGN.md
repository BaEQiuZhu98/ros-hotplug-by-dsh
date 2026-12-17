# 5.3 独立看门狗设计

日期：2026-12-17

适用范围：5.3 的独立看门狗检测与告警接口。5.8 在这个接口上补全安全包络、实际独立停止、故障注入和响应阈值验证。

## 1. 一句话

独立看门狗是一个单独运行、自己定时、自己判断的节点。它不依赖执行器报告“我还活着”，而是根据执行器/规划器心跳、当前步骤是否按期限推进、控制器活动、关节数据和 TF 是否新鲜，判断当前运行还能不能继续。

## 2. 边界

- 5.3 负责：心跳协议、看门狗节点、结果/序列/取消超时判断、控制器活动检查、数据新鲜度检查、健康状态、停止请求。
- 5.8 负责：将停止请求变成导航停止、轨迹取消、夹爪保持等实际安全动作；注入故障；冻结告警和停止响应阈值。
- 不实现硬件急停、安全认证和实时控制保证；看门狗在 Gazebo 仿真中验证。
- 看门狗只使用运行时数据源，不订阅 Gazebo 真值，不用 `/world_state` 代替物理状态。

## 3. 总体结构

```text
Executor ── /watchdog/heartbeat ──┐
Planner  ── /watchdog/heartbeat ──┤
                                  ├─ WatchdogNode
/joint_states, /tf ───────────────┤    ├─ 检查器
/controller_manager/activity ─────┘    ├─ 定时器
/controller_manager/list_controllers ──┤
                                       ├─ /watchdog/health
                                       └─ /watchdog/stop_request
```

看门狗是单独的可执行进程，例如 `ros2 run biadapt_orchestrator watchdog`。它不能做成执行器内部的定时器；执行器进程卡死或退出时，看门狗必须仍然运行并报警。

建议目录：

```text
biadapt_ws/src/biadapt_orchestrator/biadapt_orchestrator/
  watchdog_node.py        # ROS 订阅、定时器、服务、发布
  watchdog_logic.py       # 纯判定逻辑，不依赖 ROS
biadapt_ws/src/biadapt_orchestrator/config/watchdog.yaml
doc/stage/STAGE5-WATCHDOG-DESIGN.md
```

## 4. 消息接口

在 `biadapt_skill/msg` 中增加三个消息；该包已经是项目的接口包。

### 4.1 `ExecutionHeartbeat.msg`

```text
std_msgs/Header header
string node_name          # skill_executor / planning_llm
string run_id
string goal_id
int32 step_id
string step_token         # 当前步骤或 LLM 尝试的唯一标识
string state              # idle / running / canceling
string phase              # planning / executing / waiting_result
string current_skill      # 当前技能名；没有则为空
float64 requested_duration_s  # wait 的请求时长；其他技能为 0
bool active
```

看门狗不依赖心跳里的时钟计算超时。它记录自己第一次看到某个 `step_token` 的单调时钟时间；同一个 token 持续存在超过对应期限就判结果超时。这样不受仿真时间暂停和节点时钟偏差影响。

`step_token` 建议格式：

```text
run_id:goal_id:step_id:attempt
```

每次换技能、重试或开始新的 LLM 请求都换 token。

### 4.2 `WatchdogStatus.msg`

```text
std_msgs/Header header
string state              # startup / idle / ok / alarm
bool healthy
string run_id
string goal_id
string[] reason_codes
string[] details
```

看门狗按 5 到 10 Hz 发布状态。报警时 `state=alarm`、`healthy=false`，reason 记录失败源和原因。

### 4.3 `SafetyStopRequest.msg`

```text
std_msgs/Header header
string run_id
string goal_id
int32 step_id
string reason_code
string reason
```

5.3 发出停止请求；5.8 的独立停止路径订阅它并执行导航停止、轨迹取消、夹爪保持等动作。

## 5. 四项检查

### 5.1 执行器/规划器心跳

看门狗订阅 `/watchdog/heartbeat`，记录每个 `node_name` 的最后接收时间、当前 run/goal、step_token、state。

判定：

- 心跳周期目标 10 Hz；
- 心跳丢失初始阈值 0.5 s，即约 5 个周期；
- 只有在“上一次心跳显示 active run”时，心跳丢失才触发运行报警；
- 空闲时心跳仍发布，但心跳短暂缺失只更新健康状态，不触发运动停止；
- 新 run 的 run_id 覆盖旧 run 的看门狗上下文；旧 run 的迟到心跳按 run_id 丢弃。

注意：心跳不能只在动作结果回调或技能循环里发。执行器/规划器需要一个独立的心跳线程或独立定时器。否则等待 LLM、等待子 action 结果时，心跳会停，看门狗会误判为进程死亡。

### 5.2 结果超时

每个技能、FJT、LLM 请求、整段序列都必须有期限。初始值按 D50/D63：

| 对象 | 初始期限 |
|---|---|
| wait | 请求时长 + 2 s |
| 导航 | 180 s |
| 双臂/单臂抓取 | 60 s |
| 垂直移动 | 30 s |
| 释放 | 20 s |
| 复位 | 30 s |
| FJT 结果等待 | 30 s |
| LLM 单次请求 | 60 s，最多 1 次重试 |
| 整段序列 | 600 s |
| 取消宽限 | 5 s |

看门狗自己加载期限表，不直接把心跳里报的 deadline 当作事实。判定方式：

1. 收到 active 心跳，取 `current_skill`、`step_id`、`step_token`；
2. 第一次看到 token，记录本地 `token_started_at`；
3. 同一 token 持续存在超过当前技能期限，报警 `RESULT_TIMEOUT`；
4. token 变化时重置本地计时；
5. `run_id` 首次出现时记录 `run_started_at`，超过 600 s 报警 `SEQUENCE_TIMEOUT`；
6. 心跳 state 变成 `canceling`，超过 5 s 报警 `CANCEL_TIMEOUT`。

`wait` 的期限按心跳中的 `requested_duration_s + 2` 计算；其他技能看期限表；LLM 每次尝试单独计时。

FJT（`FollowJointTrajectory`）结果等待 30 s 发生在技能 action server 内部。发送 FJT 的技能进程要发布自己的心跳，或在技能结果前报告当前 FJT 的 token 与期限；否则看门狗只能看到“60 s 抓取技能期限”，无法单独发现 30 s FJT 卡住。5.3 的技能侧期限与结果上报必须覆盖这一点，5.6 的抓取动作继续补充接触判据。

结果超时和心跳丢失是两类故障：

- 心跳还在，但 step_token 很久不变：`RESULT_TIMEOUT`；
- 心跳本身停止：`EXECUTOR_HEARTBEAT_LOST` 或 `PLANNER_HEARTBEAT_LOST`。

### 5.3 控制器活动

看门狗需要同时做两件事。

第一，订阅 `/controller_manager/activity`，跟踪控制器状态变化：

- 控制器变成 inactive、unconfigured、error；
- 必需控制器不在 active 集合；
- 记住最近一次 activity 事件。

第二，周期调用 `/controller_manager/list_controllers`，例如 1 Hz：

- 确认 controller_manager 仍能响应；
- 读取当前控制器列表和状态；
- 服务超过 0.5 s 不返回记 `CONTROLLER_QUERY_FAILED`。

`/controller_manager/activity` 是事件驱动的，没有状态变化时可能没有新消息。因此不能把“activity 最后一条消息已经很久”直接当作控制器失联；控制器 liveness 由周期查询证明。

初始必需控制器：

```text
joint_state_broadcaster
diff_drive_controller
left_arm_controller
right_arm_controller
left_gripper_finger_l_controller
left_gripper_finger_r_controller
right_gripper_finger_l_controller
right_gripper_finger_r_controller
```

按当前技能需要可配置成全局必需集合或按技能集合；5.3 先采用全局必需集合，5.6 如有特殊控制器再扩展。

### 5.4 数据新鲜度

5.3 先检查：

- `/joint_states`；
- `/tf` 中运行需要的坐标变换。

`/joint_states`：

- 记录最后一条有效消息的本地接收时间；
- 检查消息是否至少包含必需关节；
- 超过初始阈值 0.2 s 报 `JOINT_STATES_STALE`。

`/tf`：

- 不能只检查“最近有没有任意 TF 消息”；
- 按配置检查必需变换，例如基座到左右臂、基座到相机；
- 使用 `tf2_ros` 查询必需变换是否存在、是否过期；
- 缺失或超过初始阈值 0.5 s 报 `TF_STALE`。

数据新鲜度判定使用本地接收时间；消息头时间另外记录，用来排查仿真时间和实际时间不一致的问题。

相机、检测、导航数据由 5.5、5.7、5.8 追加到数据源表，不放进 5.3 的硬编码检查。

## 6. 健康状态、告警锁存和停止请求

看门狗自己的状态：

```text
STARTUP → IDLE → OK
                 ↓
               ALARM（锁存）
                 ↓
              RESET 后才能回到 OK
```

- `STARTUP`：等待启动宽限期（初始 10 s）、首个心跳、控制器和数据稳定；不因启动过程短暂缺数据立刻报警。5.3 完整栈实测控制器在约 7 s 完成激活，10 s 为启动抖动留出余量。
- `IDLE`：没有 active run；记录健康状态，不因缺少当前步骤结果报警。
- `OK`：active run 的所有检查通过。
- `ALARM`：任一检查失败；报警原因写入 `WatchdogStatus`；首次进入 ALARM 时发布一次 `SafetyStopRequest`；之后锁存，不因数据恢复自动清除。
- 清除：新 run 或显式 `/watchdog/reset` 服务；5.8 决定复位与安全状态的关系。

故障原因码初始集合：

```text
EXECUTOR_HEARTBEAT_LOST
PLANNER_HEARTBEAT_LOST
RESULT_TIMEOUT
SEQUENCE_TIMEOUT
CANCEL_TIMEOUT
CONTROLLER_NOT_ACTIVE
CONTROLLER_QUERY_FAILED
JOINT_STATES_STALE
TF_STALE
```

## 7. 初始配置

`config/watchdog.yaml` 只放看门狗自己的检测参数；技能期限表放在 5.3 的执行期限配置，二者分开冻结。

```yaml
watchdog:
  heartbeat_hz: 10.0
  heartbeat_timeout_s: 0.5
  startup_grace_s: 10.0
  controller_query_period_s: 1.0
  controller_query_timeout_s: 0.5
  joint_states_timeout_s: 0.2
  tf_timeout_s: 0.5
  required_controllers:
    - joint_state_broadcaster
    - diff_drive_controller
    - left_arm_controller
    - right_arm_controller
    - left_gripper_finger_l_controller
    - left_gripper_finger_r_controller
    - right_gripper_finger_l_controller
    - right_gripper_finger_r_controller
  required_tf_frames:
    - [base_link, left_base_link]
    - [base_link, right_base_link]
    - [base_link, head_link]
```

以上是初始值；5.3 完整栈实测后，`startup_grace_s` 定为 10.0 s。它只控制启动阶段的误报窗口，不属于执行期限/取消宽限台账 T-DL，因此不新增阈值条目。告警产生时间和停止响应时间按 5.1 初始 0.5 s / 1.0 s，由 5.8 冻结。

## 8. 实现顺序

1. 在 `biadapt_skill/msg` 加 `ExecutionHeartbeat`、`WatchdogStatus`、`SafetyStopRequest`。
2. 增加 `watchdog.yaml` 和期限表。
3. 先写 `watchdog_logic.py`：输入心跳、时钟、控制器状态、数据年龄，输出健康状态和原因；不依赖 ROS。
4. 写 `watchdog_node.py`：订阅、定时器、控制器服务客户端、数据检查、健康发布、停止请求、reset 服务。
5. 在执行器和规划器各自增加独立心跳线程/定时器，报告当前 run/goal/step/token/state。
6. 在 `run.launch.py` 增加 `run_watchdog`，启动独立 watchdog 进程。
7. 补单元测试和运行测试。

## 9. 测试

纯逻辑测试：

- 心跳正常，不报警；
- 心跳丢失，在阈值内报警；
- token 不变超过期限，结果超时；
- token 变化，计时重置；
- 序列超过 600 s；
- canceling 超过 5 s；
- 控制器 inactive；
- 控制器服务无响应；
- activity 长时间无事件但周期查询正常，不报警；
- joint_states 停流；
- 必需 TF 缺失或过期；
- 空闲和启动宽限不误报；
- 旧 run 心跳/结果被忽略；
- ALARM 锁存，重复不重复发停止请求。

运行测试：

- 停执行器心跳；
- 让技能 action 不返回；
- 停 joint_states；
- 停 TF；
- 停用控制器；
- 确认看门狗发布停止请求，执行器/规划器收到取消，5.8 后续执行安全停止。

## 10. 常见坑

- `/controller_manager/activity` 是事件流，不是心跳；不能只按最后事件年龄判定。
- 动作结果不是普通话题，不要在 watchdog 里订阅“结果话题”；用执行器心跳和 token。
- 心跳不能在会阻塞的 execute 回调里发；单独线程或定时器。
- 看门狗与执行器使用同一仿真时间判断失联会受仿真暂停影响；心跳和硬超时用本地单调/墙钟。
- 数据年龄要记录本地接收时间，不能只看 header 时间。
- `/world_state` 是逻辑状态，不是物理安全状态；看门狗用 joint_states、TF、controller 状态。
- 启动阶段和空闲阶段不能按运行阶段报警。
- 故障恢复后不能自动清除被锁存的报警；需复位或新 run。
- 旧 run 的迟到消息不能修改新 run 的看门狗状态。
- 不要把 5.8 的导航停止、轨迹取消、夹爪保持逻辑塞进 5.3；5.3 先稳定发出停止请求，5.8 负责执行和注入验证。
