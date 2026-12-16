# 阶段 4 红队评审（独立复核）

评审时间：2026-12-12。评审方式：独立通读文档、代码、`.myfile/Archive/runs.md` 与 `/root/.ros/log/2026-12-12-*` 原始日志，不采信转述；未运行仿真，未修改任何业务代码。

证据来源：

- 文档：`doc/PLAN.md`、`doc/TASKS.md`、`doc/DECISIONS.md`（D25/D30~D38）、`doc/RISKS.md`、`doc/ANSWER-REVIEW.md`、`doc/tasks/4.1.md`~`4.4.md`、`doc/stage/STAGE4-GATE.md`。
- 代码：`biadapt_ws/src/biadapt_skill/`（action/msg/srv、`config/biadapt_skill.yaml`、CMakeLists）、`biadapt_ws/src/biadapt_orchestrator/`（registry/executor/planner、`skill_manage.py`、`world_state_manage.py`、`contract_loader.py`、`llm/`、`config/planner.yaml`、launch）、`biadapt_ws/src/biadapt_move_group/`（`biadapt_arm_skill_action.cpp`、`biadapt_arm_task.cpp`、`biadapt_skill_action_utils.hpp`、`biadapt_move_group.cpp`、SRDF）。
- 运行归档：`.myfile/Archive/runs.md` 的 `# 4.1`（277 行起）、`# 4.2`（325 行起）、`# 4.3`（540 行起）、`# 4.4`（627 行起）。
- 原始日志：`/root/.ros/log/python3_100022_1797045867050.log`（11:24 会话执行器）、`/root/.ros/log/python3_105166_1797046322611.log`（11:32 会话执行器）、`/root/.ros/log/move_group_99434_1797045863106.log`、`/root/.ros/log/move_group_105279_1797046324921.log`、`/root/.ros/log/biadapt_move_group_99436_1797045863111.log`、`/root/.ros/log/biadapt_move_group_105281_1797046324927.log`。
- 环境事实：`rclpy` 实现 `/opt/ros/jazzy/lib/python3.12/site-packages/rclpy/action/server.py`；`controller_manager_msgs` 消息定义 `/opt/ros/jazzy/share/controller_manager_msgs/msg/`。

说明：`runs.md` 是整理后的归档，本评审用原始 ROS 日志交叉核对；原始日志只在本机存在，属于本次评审可用的主机证据。

---

## 结论

**补充后重审。**

依据：

1. **4.4 的「3 次均成功」不成立。** 11:24 与 11:32 两次会话各执行了三段序列，第三次都在 `dual_arm_vertical up` 处失败（11:24 会话的第三段仍是禁用 `wait` 的重复段，11:32 会话的第三段是恢复 `wait` 后的段）：`dual_arm_vertical is exectue failed, reason: moveDualLift failed`（`/root/.ros/log/python3_100022_1797045867050.log:34`、`/root/.ros/log/python3_105166_1797046322611.log:34`）。根因可从 move_group 日志直接读出：`CheckStartStateCollision failed ... left_gripper_finger_l_link - left_gripper_finger_r_link`（`move_group_99434...:544`、`move_group_105279...:544`）。`runs.md` 的 `# 4.4` 在失败前截断（`runs.md:1024-1028`），未记录失败；4.4 任务卡验收第 3 条却已判过（`4.4.md:42`、`4.4.md:66`）。
2. **执行器与规划器的取消链路不可用。** 两个 Python `ActionServer` 都没有传 `cancel_callback`，`rclpy` 默认回调返回 `REJECT`（`rclpy/action/server.py:195-197`），因此 `is_cancel_requested` 不会被置位；4.2 验收第 5 条「取消执行」没有实现，归档中的「动态取消」实际是运行中禁用 `dual_arm_reset`（`runs.md:446-477`），不是 cancel。
3. **世界状态不是物理状态的函数。** `navigate_to_pose` 是打桩，却带 `target_object_reachable` 效果；执行器把它当作无条件的「物体又可达」重置。4.4「禁用」段在 `obj_state=2`（HANDLING）下仍执行了第二次 `dual_arm_pick`（`runs.md:883-893`），说明「先放手再抓」的语义门禁可以被一个打桩技能绕过。没有物体位姿、掉落阈值或夹持位置的量化判据；阶段 4 pre-mortem 的硬约束「不补量化判据不进入 4.4」（`RISKS.md:60`）未执行。
4. **4.1 的多项输出/验收未达成，但任务已标「已完成」。** plan 缓存未实现（`biadapt_arm_task.cpp:84-151` 每次重新 plan）、effort 未配置化（`biadapt_arm_task.cpp:191/201` 仍硬编码 ±0.2）、FJT 结果等待没有超时（`biadapt_arm_task.cpp:117-121`），而 `4.1.md:54` 的验收第 7 条、`4.1.md:88-90` 的输出项仍写在这些能力上；`TASKS.md:40` 已标完成。
5. **阶段门自身未闭环。** `STAGE4-GATE.md:76-82` 的 5 道闭卷题没有答案，`STAGE4-GATE.md:88-94` 的 5 项通过条件全部未勾选，4.4 却在 `TASKS.md:43` 标「已完成」。按 `ANSWER-REVIEW.md:48` 的阶段门条件，当前不能判阶段 4 通过。

方向性能力未被否定：五份契约的骨架已落地；`/skill_set`、`/world_state` 的 transient local QoS 在代码中一致；嵌套 `SkillResult` 的读取路径正确；`Wait.duration` 与 yaml 一致；多段完整「自然语言 → 规划 → 执行」成功（4.3 一次、4.4 前两段）；API key 只从环境变量读取且未进仓库；未发现把阶段 6 的残差检测或故障重规划做进阶段 4 的超范围实现。因此判「补充后重审」，不判「不通过」。

前置条件：若 4.4 第三次运行的失败不能定位并修复、且不能用三次连续成功重跑并完整归档，则 4.4 验收转为「不通过」，阶段 4 不能关门。

---

## 零、问题总表（P0/P1/P2）

### P0

| 编号 | 维度 | 文件:行 | 问题 | 修复方向 |
|---|---|---|---|---|
| P0-1 | 可复现性 / 阶段目标 | `runs.md:1024-1028`；`/root/.ros/log/python3_100022...:34`；`/root/.ros/log/python3_105166...:34`；`move_group_99434...:544`；`move_group_105279...:544` | 4.4 第三次运行在 `dual_arm_vertical up` 失败，归档在失败前截断；「3 次均成功」不成立 | 修自碰与空夹判据；三次连续成功重跑；完整记录每次结果，失败也归档 |
| P0-2 | 安全边界 / 接口 | `executor_node.py:29`、`planner_node.py:50`；`rclpy/action/server.py:195-197` | `ActionServer` 未传 `cancel_callback`，默认拒绝 cancel；`is_cancel_requested` 不可达 | 传接受 cancel 的回调；执行器取消当前技能；补 cancel 实测 |
| P0-3 | 模型与物理 | `skill_manage.py:25-40`；`planner_node.py:236-249`；`biadapt_skill.yaml:14-15/27-32`；`runs.md:883-893` | 打桩 `navigate_to_pose` 的 `target_object_reachable` 被当作状态重置；HANDLING 状态下第二次 `pick` 被执行；无物体位姿/掉落判据 | 建状态转移表；去掉打桩技能的副作用；pick 增加 `not holding` 前置；补物体位姿与掉落阈值 |
| P0-4 | 阶段目标 / 治理 | `STAGE4-GATE.md:76-94`；`TASKS.md:40-43`；`4.4.md:42` | 阶段门 5 题无答案、5 项条件未勾选；4.4 在失败未归档的情况下标完成 | 答闭卷题、勾条件、修正 4.4 状态；补 4.1 未达项或 ADR |

### P1

| 编号 | 维度 | 文件:行 | 问题 | 修复方向 |
|---|---|---|---|---|
| P1-1 | 模型与物理 | `biadapt_arm_task.cpp:51-75/189-207`；`biadapt.base.xacro:15-28`；`move_group_99434...:544` | `closeGripper` 只判速度归零，空夹也返回成功；SRDF 未禁用左右手指互碰，闭合空夹后下一步规划 `CheckStartStateCollision` 失败 | 加手指位置/物体存在判据；禁用 `finger_l-finger_r` 碰撞对，或空夹时保持开口 |
| P1-2 | 接口与话题 | `biadapt_move_group.cpp:19-24`；`biadapt_skill.yaml:93-106`；`runs.md:624` | `single_arm_pick` 被注册表宣告可用，但 action server 未实例化；执行器 5 s 后报 `action server unavailable` | 注册 `SingleArmPickAction`，或从 yaml 移除；注册表增加服务端健康检查 |
| P1-3 | 安全边界 | `planner_node.py:146-156/178-186`；`deepseek.py:71-72` | 规划器只捕获 `PlannerErr`；`LLMError`/`LLMParseError` 逃出回调后 `goal_handle_` 不清空，后续 goal 永久 busy；HTTP 429 分支引用未定义的 `exc`，触发 `NameError` | 捕获 `LLMError` 并统一走 `_abort`/重试；修 429 分支；异常路径清空 `goal_handle_` |
| P1-4 | 模型与物理 | `skill_manage.py:32/34-40/88-89`；`biadapt_skill.yaml:72-75` | `released_object` 前置条件绑到 `_check_stub`，reset 不受「已松爪」约束；`move_away_object` 效果在 yaml 中声明，但 `effort_func_maps` 没有该键，状态不更新，`_update_object_state` 分支不可达 | `released_object` 用真实状态检查；补 `move_away_object` 映射或删掉该效果；reset 前检查 `not holding` |
| P1-5 | 模型与物理 | `biadapt_skill.yaml:26/101`；`biadapt_arm_skill_action.cpp:17/206`；D25/D33 | 同一组合物体在 `dual_arm_pick` 中叫 `cube`，在 `single_arm_pick` 中叫 `composite`；物理对象是 D25/D33 的组合物体 | 统一对象 ID 与枚举；修改 yaml、C++、提示词和文档 |
| P1-6 | 安全边界 | `biadapt_arm_task.cpp:117-121`；`4.1.md:90` | `left_result_future.get()`/`right_result_future.get()` 没有超时，FJT 不响应时 worker 永久阻塞；4.1 要求「wait() 加超时」未达成 | 用 `wait_for` + 超时；超时后 abort 并记录；补注入实验 |
| P1-7 | 可复现性 | `biadapt_arm_task.cpp:84-96`；`4.1.md:54`；`orchestrator.launch.py:13-36` | plan 缓存未实现；effort 未配置化；`orchestrator.launch.py` 未设置 `use_sim_time`；4.1 验收 7/8 未达成 | 实现 plan 缓存或正式记债；effort 读参数；launch 统一 `use_sim_time` |
| P1-8 | 可复现性 | `4.2.md:52`；`runs.md:446-477` | 4.2 验收第 5 条「取消执行」没有 cancel 实测；归档的「动态取消」是运行中禁用技能 | 补 `ros2 action cancel` 实测；记录当前技能是否停止、返回状态 |
| P1-9 | 可复现性 | `planner.yaml:3`；`deepseek.py:84-89`；D34 | 模型名是未固定版本的 `deepseek-chat` 别名，客户端丢弃响应中的 `model`/`id`，归档无法证明哪一版模型生成了计划 | 固定版本或记录响应元数据；归档写入模型标识 |
| P1-10 | 接口与话题 | `4.3.md:45-46`；`planner_node.py:242`；`WorldState.msg:1-4` | 文档写「规划器不重复做前置检查」「WorldState 有 `object_state`/`held_object`」；代码在规划时检查前置条件，消息只有 `obj_state`，无 `held_object` | 文档与代码二选一；补 `held_object` 或删除文档字段；规划器只做白名单/参数校验 |
| P1-11 | 可复现性 | `runs.md:762-776/883-893/1024-1028` | 4.4 归档拼接两次会话（序列/禁用来自 11:24，恢复来自 11:32），且恢复段截断；第一次规划需要 `navigate` 重试才通过 | 一次验收只用同一会话；保留失败记录；提示词示例覆盖前置状态 |

### P2

| 编号 | 维度 | 文件:行 | 问题 | 修复方向 |
|---|---|---|---|---|
| P2-1 | 接口 | `PlanAndExecute.action:13`；`planner_node.py:129-138` | `phase` 声明 `planning/retrying/executing`，代码从不发 `planning` | 规划开始时发 `planning` |
| P2-2 | 接口 | `planner_node.py:154` | 重试时把错误追加进 `instruction_`，多次重试累积重复文本 | 用「原始指令 + 最后一次错误」覆盖 |
| P2-3 | 接口 | `planner_node.py:193-199` | prompt/result 全量 `json.dumps` 进 INFO 日志 | 降 DEBUG 或删除 |
| P2-4 | 接口 | `4.1.md:48`；`4.4.md:15`；`biadapt_skill.yaml` | 4.1 验收写「六个技能」，实际 7 个 action；4.4 输入写 6 个技能 action | 统一为 7 个（含打桩）并说明 |
| P2-5 | 接口 | `contract_loader.py:24`；`SkillContract.msg:5` | `depends` 只装载，不被规划器/执行器消费 | 用 `depends` 做臂可用性检查，或从契约移除 |
| P2-6 | 安全边界 | `executor_node.py:117` | `index_ > len` 与 `_run_next` 的 `>=` 重复，且 `_abort` 在空 steps 时索引越界风险 | 改为单一入口，`_current_skill()` 做边界保护 |
| P2-7 | 安全边界 | `biadapt_arm_skill_action.cpp:165-180`；`biadapt_skill_action_utils.hpp:108-112` | `WaitAction` 只在 sleep 前检查 cancel；C++ `handleCancel` 接受后，运动中不检查 `is_canceling()` | 分段 sleep；运动中检查 cancel |
| P2-8 | 接口 | `ExecuteSkillSeq.action:1-9`；`4.2.md:30` | Result 只有成功/失败字段，没有任务卡写的「每步结果」 | 补每步结果数组或改任务卡 |
| P2-9 | 模型 | `skill_manage.py:38-39`；`4.3.md:14` | `vertical_movement`/`at_home` 只走 `_check_stub`，不写世界状态；`at_home` 不参与任何前置条件 | 补 `at_home`/`vertical_movement` 状态，或明确不追踪 |
| P2-10 | 可复现性 | `orchestrator.launch.py:13-36`；`rclpy.shutdown()`（`executor_node.py:178`、`planner_node.py:269`、`registry_node.py:51`） | orchestrator 三个节点不设 `use_sim_time`；退出用 `rclpy.shutdown()`，Ctrl+C 已知报 `RCLError` | 加 `use_sim_time` 参数；改 `try_shutdown()` |
| P2-11 | 阶段目标 | `PLAN.md:74`；`4.3.md:7` | PLAN 写「阶段 4 静态快照」，实现与 4.3 任务卡是「持续动态」 | 同步 PLAN 为「持续动态」 |
| P2-12 | 阶段目标 | `4.4.md:31`；`DECISIONS.md` 无对应 ADR | 4.4 复核段记录 `Wait.action` 从字符串改为 `float64`；4.4 边界写「不改 4.1/4.2/4.3 代码」，DECISIONS 未找到对应变更单 | 补变更单，或把该修复归到 4.1 的收尾 |

---

## 一、模型与物理正确性

### 已核实一致的部分

- `Wait.action` 的 `float64 duration` 与 `biadapt_skill.yaml:83-88` 的 `duration: double, min 0.0, max 10.0` 一致；C++ 的 `WaitAction::validateGoal`（`biadapt_arm_skill_action.cpp:156-163`）同样拒绝 `<0` 或 `>10`。4.4 运行中 `wait 1.0` / `wait 2.0` 都按值执行（`runs.md:768/772`）。
- `DualArmVertical` 的 `direction` 枚举 `up/down` 与 C++ 校验一致（`biadapt_arm_skill_action.cpp:122-129`）。
- `WorldState.msg` 的 `OBJ_INIT/OBJ_REACHABLE/OBJ_HANDLING = 0/1/2` 与 `skill_manage.py` 的状态使用一致：4.4 持有段的 prompt 显示 `obj_state=2`（`runs.md:785`），4.3 release 后的 prompt 显示 `obj_state=1`（`runs.md:604`），分别对应 `pick` 的 `holding_object` 与 `release` 的 `released_object` 效果。
- `dual_arm_pick` 的动作链「no_touch → 开爪 → touch → 合爪」在 4.1 的多次运行和 4.4 的前两段运行中都能完成；`moveDualArmToPose` 已检查 FJT 的 `ResultCode` 与 `error_code`（`biadapt_arm_task.cpp:126-143`），比阶段 3 的「无条件打印 done」有改进。

### P0-1 4.4 第三次运行失败，归档未记录；「3 次均成功」不成立

**文件与证据**

- `runs.md:1024-1028` 是 4.4「恢复」段的最后几行：执行 `navigate_to_pose`、`dual_arm_pick`、`dual_arm_vertical up`，文件到此结束。
- 同一时段的主机原始日志继续记录：
  - `/root/.ros/log/python3_105166_1797046322611.log:31-34`：`dual_arm_pick` 完成后 `dual_arm_vertical up`，随后 `[ERROR] ... dual_arm_vertical is exectue failed, reason: moveDualLift failed`。
  - `/root/.ros/log/python3_100022_1797045867050.log:31-34`：11:24 会话的第三次运行同样在 `dual_arm_vertical up` 失败。
  - `/root/.ros/log/move_group_99434_1797045863106.log:544` 与 `/root/.ros/log/move_group_105279_1797046324921.log:544`：`CheckStartStateCollision failed, because '1 contact(s) detected : left_gripper_finger_l_link - left_gripper_finger_r_link'`。
  - `/root/.ros/log/biadapt_move_group_99436_1797045863111.log:168-170` 与 `/root/.ros/log/biadapt_move_group_105281_1797046324927.log:168-170`：`Planning request aborted`、`MoveGroupInterface::plan() failed or timeout reached`、`left arm plan failed`。
- 4.4 任务卡验收第 3 条要求「穿插指令重复 3 次，均成功（或记录失败原因并判断是否代码问题）」（`4.4.md:42`、`4.4.md:66`）。归档只到失败前，失败原因、判定和处理都没有记录。

**判断**

失败发生在系统自生成的状态里：前两段运行各执行过一次 `dual_arm_pick`，第三次运行再次 `pick` 后左手夹爪以空夹闭合，下一步规划在起点碰撞检查被拒绝。这条链路上没有 LLM 输出错误，也没有外部故障注入。4.4 的「3 次均成功」结论没有证据支持。

**修复方向**

1. 先修物理与模型：在 SRDF 中对左右两指增加 `disable_collisions`（或让空夹时保持开口间隙），并在 `closeGripper` 后检查手指位置是否处于「中间夹住」而不是「完全闭合」；完全闭合且无物体时让 `dual_arm_pick` 失败，而不是返回成功。
2. 修状态机：`dual_arm_pick` 增加 `not holding_object` 前置条件；`navigate_to_pose` 的打桩效果不得把 HANDLING 重置为 REACHABLE；`release` 后再 `pick` 要走真实状态，而不是靠 `navigate` 打桩。
3. 重跑 4.4：同一会话内连续三次「拿起方块，举高，等 1 秒，降低，等 2 秒，再举高方块，降低」，每次记录 `/plan_and_execute` 的 Result、执行器逐步日志、失败原因；三次失败也原样归档，再判断是否代码问题。

### P0-3 世界状态不是物理状态的函数，打桩 `navigate_to_pose` 可以无条件重置状态

**文件与证据**

- `biadapt_skill.yaml:14-15` 给 `navigate_to_pose` 声明 `effects: [target_object_reachable]`；`biadapt_arm_skill_action.cpp:182-202` 的 `NavigateToPoseAction::executeAction` 直接返回 `stub done`，不移动底盘。
- `skill_manage.py:81-87` 把 `target_object_reachable` 映射为 `OBJ_REACHABLE`；`executor_node.py:113-115` 在技能成功后无条件 `update_effect`。
- 4.4「禁用」段：规划时 `obj_state=2`（`runs.md:785` 的 prompt），第一次规划 `dual_arm_pick` 因 `target_object_reachable` 失败（`runs.md:833` 的重试提示），重试后 LLM 在前面加了 `navigate_to_pose`，随后执行器依次执行 `navigate → pick → vertical up/down/up/down`（`runs.md:883-893`）。`pick` 在已经持有的状态下再次执行，执行器没有拒绝。
- 4.4「序列」段同样靠 `navigate` 作为第一个状态重置步骤才通过规划（`runs.md:762-776`）。
- `released_object` 前置条件在 `skill_manage.py:32` 绑定 `_check_stub`，恒为真；`dual_arm_reset` 的 `preconditions: [left_arm_controller_active, right_arm_controller_active, released_object]`（`biadapt_skill.yaml:69-72`）因此不检查「是否已经松爪」。
- `dual_arm_reset` 的 `effects` 包含 `move_away_object`（`biadapt_skill.yaml:73-75`），但 `effort_func_maps`（`skill_manage.py:34-40`）没有 `move_away_object` 键；`_update_object_state` 中虽然有 `move_away_object → OBJ_INIT` 分支（`skill_manage.py:88-89`），但永远不会被调用。4.3 的 release→reset 之后规划器看到的 `obj_state=1`（`runs.md:604`），与「reset 应把状态改成 INIT」的 yaml 语义不一致，原因就是该效果被跳过。

**判断**

世界状态是「技能执行日志的累加」，不是「实测物体/夹爪状态」。`navigate_to_pose` 这个打桩技能被当成通用的「物体重新可达」开关；只要 LLM 在错误序列前插入它，执行器就会放行。4.4 的第二次 `pick` 在 `obj_state=2` 下执行，按 `dual_arm_pick` 的动作链推断，它会先回 `no_touch`、开爪，再回 `touch`、合爪；这会在半空松开已经夹住的物体。归档没有物体位姿或夹持力数据，无法证明物体最终仍在夹爪里；从第三次运行的空夹自碰可以推断第二次 `pick` 之后的夹爪里没有物体。

**修复方向**

1. 建立显式状态转移表，把「技能效果」定义为对状态的确定迁移（例如 `pick` 只在 `REACHABLE` 且未持有时允许，迁移到 `HANDLING`；`release` 只在 `HANDLING` 允许，迁移到 `REACHABLE` 并记录释放高度；`reset` 不改变物体可达性）。
2. `navigate_to_pose` 在物理实现前不要声明 `target_object_reachable`；打桩技能的 effects 必须为空，或明确标注「不改变世界状态」。
3. `dual_arm_pick` 增加 `not holding_object` 前置条件；`dual_arm_release` 增加 `holding_object` 前置条件；`released_object` 用真实状态检查，不用 `_check_stub`。
4. 补物体位姿订阅（Gazebo `/model/.../pose` 或 TF）与掉落阈值；阶段 4 pre-mortem 已把这条列为进入 4.4 的硬约束（`RISKS.md:60`），不能跳过。

### P1-1 空夹闭合成功，夹爪自碰导致后续规划失败

**文件与证据**

- `biadapt_arm_task.cpp:51-75` 的 `waitFingerReady` 只读 `finger_vel_`，速度低于 `1e-3` 就返回 true；`closeGripper`（`:189-197`）在 `waitFingerReady(5)` 成功后直接返回 true，不检查手指位置或物体是否存在。
- `biadapt_arm_task.cpp:60/70` 用 `finger_vel_[name]` 的 `operator[]` 访问，未收到 `/joint_states` 时插入默认 0；4.1 评审的 C-03 已指出该风险，用户以「加 sleep 100ms」接受，未真正修复。
- `biadapt.base.xacro:15-28` 的 `arm_disable_collisions` 只禁用相邻链，不含 `gripper_finger_l_link` 与 `gripper_finger_r_link`；两指完全闭合后 MoveIt 把它们当成真实接触。
- 原始日志直接给出失败：`CheckStartStateCollision failed ... left_gripper_finger_l_link - left_gripper_finger_r_link`（`move_group_99434...:544`、`move_group_105279...:544`）。

**判断**

`dual_arm_pick` 在空夹时也会返回 success，这是第三次运行失败的入口。4.1 评审 C-11 的「只判速度即可」豁免不成立：速度归零既可能是夹住物体，也可能是两指完全闭合，二者物理后果相反。

**修复方向**

1. `closeGripper` 在速度归零后读手指位置：处于行程中间判为「夹住」，到达限位判为「空夹」，空夹返回失败。
2. 在 SRDF 中增加左右手指的 `disable_collisions`，或让空夹时保持一个最小开口；同时保留 `CheckStartStateCollision` 的拒绝能力，避免掩盖真实碰撞。
3. 在 `dual_arm_pick` 后读一次手指位置与物体位姿，作为 `SkillResult` 之外的调试记录；至少让失败有可追溯数据。

### P1-5 `cube` 与 `composite` 指同一物体，契约与 D25/D33 不一致

**文件与证据**

- `biadapt_skill.yaml:26`：`dual_arm_pick` 的 `object` 枚举是 `[cube]`；`:101`：`single_arm_pick` 的枚举是 `[composite]`。
- `biadapt_arm_skill_action.cpp:17` 只接受 `cube`；`:206` 只接受 `composite`。
- D25 定义最终物体是「带边缘+把手组合物体」（`DECISIONS.md:151-156`），D33 明确最终场景用组合物体（`DECISIONS.md:209-214`）；阶段 4 的 `dual_arm_pick` 实际夹的是这个组合物体的边缘。
- 4.3 的失败重试运行中，LLM 从 `dual_arm_pick(cube)` 重试到 `single_arm_pick(composite)`，随后执行器报 `action server unavailable`（`runs.md:624-625`）。

**判断**

同一物理对象有两个名字，且两个名字分别对应「双臂」和「单臂」技能；LLM 在两者之间选择时，名字不表达物体身份，只表达技能。这会让「对象不匹配」的错误看起来像「技能选择」错误，阶段 6 的故障移除也会受影响。

**修复方向**

1. 统一对象 ID（例如 `composite_object`），`dual_arm_pick` 与 `single_arm_pick` 都接受同一枚举；或把 `object` 参数改成可选的 `part: edge|handle`，对象身份由场景固定。
2. 同步修改 D25/D33、`biadapt_skill.yaml`、C++ `validateGoal`、`planner_node.py` 的提示词与 4.1/4.4 文档。
3. 若坚持两个名字，补一条 ADR 说明「cube 是组合物体的双臂夹取别名」，并让提示词显式写出映射。

### P1-4 `released_object` 前置条件是假检查，`move_away_object` 效果不生效

**文件与证据**

- `skill_manage.py:32`：`'released_object': self._check_stub`，恒返回 true；`dual_arm_reset` 的 `preconditions` 包含它（`biadapt_skill.yaml:69-72`），等于 reset 不受「已松爪」约束。
- `skill_manage.py:34-40` 的 `effort_func_maps` 没有 `move_away_object`；`update_effect`（`:71-79`）遇到没有映射的 effect 直接 `continue`。`skill_manage.py:88-89` 的 `move_away_object → OBJ_INIT` 分支因此不可达。
- 4.3 原始执行器日志：`release`（`python3_79999...:5`）后 `reset`（`:7`），随后规划器 prompt 显示 `obj_state=1`（`runs.md:604`），说明 reset 没有把状态改成 INIT。

**判断**

`released_object` 是状态机里唯一一个「在重置前必须满足」的条件，却用 stub 绕过；`move_away_object` 是契约里声明的效果，却没有执行。两者叠加使 `dual_arm_reset` 可以在持物状态执行，且执行后世界状态与契约不符。

**修复方向**

1. `released_object` 用 `obj_state == OBJ_REACHABLE` 或独立的 `held_object=false` 检查，不用 `_check_stub`。
2. 给 `move_away_object` 补 `effort_func_maps` 映射，或从 yaml 删除该效果；二者选一后同步 `_update_object_state`。
3. 增加 `reset` 的 `not holding_object` 前置条件，并补一次「持物状态下 reset 被拒绝」的测试。

### P1-6 双臂 FJT 结果等待无超时

**文件与证据**

- `biadapt_arm_task.cpp:117-121`：`left_result_future.get()`、`right_result_future.get()` 没有超时；`async_send_goal` 前也没有 `wait_for_action_server`。
- 4.1 任务卡 `4.1.md:90` 要求「`wait()` 加超时」；4.1 评审 C-02 修复的是「navigate 空实现」，不是 FJT 等待超时。
- 原始日志中的失败是 `plan()` 失败，不是 FJT 挂死，所以这次没有触发；但阶段 3 已出现过 `MoveGroupInterface::move() failed or timeout` 后进程不响应 SIGINT 的记录（`STAGE3-RED-TEAM.md:165`），风险仍在。

**判断**

当前失败路径能返回 false，但等待路径没有上界。控制器不响应时，`SkillExecutor` 的唯一工作线程会永久阻塞，后续技能 goal 排队不执行，执行器也无法 cancel（cancel 本身还被默认拒绝）。

**修复方向**

1. 用 `future.wait_for(timeout)` + 超时后 `return false`；两个 future 都要有超时，避免只等左臂。
2. 发送 goal 前 `wait_for_action_server(5s)`，失败立即返回。
3. 补一次「停掉 JTC / 不响应」的注入实验，验证有限时间内 abort 并打印原因。

---

## 二、接口与话题一致性

### 已核实一致的部分

- `SkillContract.msg` 的 9 个字段与 `contract_loader.build_contract`（`contract_loader.py:18-29`）逐项对应；`SkillSet.msg` 的 `SkillContract[] skills` 与 `registry_node.py:22-25` 的发布一致；`ConfigSkill.srv` 的 `skill_name/enabled → success/message` 与 `registry_node.py:28-41` 一致。
- `ExecuteSkillSeq.action` 的 Goal `SkillStep[]`、Feedback `current_index/current_skill`、Result `success/failed_index/failed_skill/failed_reason` 与 `executor_node.py` 的读写一致；`PlanAndExecute.action` 的 Goal/Feedback/Result 与 `planner_node.py` 的读写一致。
- 嵌套 `SkillResult` 的读取正确：每个技能 action 的 `Result.result` 是 `SkillResult`，执行器在 `executor_node.py:154` 用 `response.result.result` 读取；`ExecuteSkillSeq.Result` 本身没有嵌套 `SkillResult`，规划器在 `planner_node.py:183` 直接读 `response.result`，两者没有混淆。
- yaml 的 `action_type` 字符串 `biadapt_skill/action/Xxx` 能被 `contract_loader.make_action_client` 的 `split('/')` 正确解析；`action` 字段的 `/dual_arm_pick` 等与 C++ `SkillActionBase("dual_arm_pick", ...)` 的相对名展开后一致（`biadapt_arm_skill_action.hpp:25/40/55/70/85/100/115`）。
- `/skill_set` 与 `/world_state` 在 registry/executor/planner 三处的 QoS 都是 `QoSProfile(depth=1, durability=TRANSIENT_LOCAL)`（`registry_node.py:15`、`world_state_manage.py:14`）；`/controller_manager/activity` 的订阅端也是同一 QoS（`world_state_manage.py:21-22`）。4.3/4.4 的 prompt 中 `active_controller` 列表被填充，说明该 QoS 与实际 publisher 兼容；`/skill_set` 迟到订阅者能收到，4.3 prompt 中 7 个技能契约完整出现（`runs.md:554`）。
- `Wait.action` 的 `duration`、`DualArmPick.action` 的 `object`、`DualArmVertical.action` 的 `direction`、`NavigateToPose.action` 的 `target` 与对应 yaml 的 `params` 名称一致；`single_arm_pick` 的 `object` 也一致（但见 P1-2）。
- `LifecycleState.PRIMARY_STATE_ACTIVE` 与 `ControllerManagerActivity.controllers[].state.id` 的字段结构匹配（`NamedLifecycleState.msg` 的 `name`/`state`），4.2 的 controller inactive 运行中前置条件确实被触发（`runs.md:500-540`）。

### P0-2 取消链路不可用

**文件与证据**

- `executor_node.py:29`：`ActionServer(self, ExecuteSkillSeq, '/execute_skill_sequence', self.execute_cb)`，没有 `cancel_callback`。
- `planner_node.py:50`：`ActionServer(self, PlanAndExecute, '/plan_and_execute', self.plan_execute_cb)`，同样没有 `cancel_callback`。
- `rclpy.action.server.ActionServer.__init__` 的默认参数是 `cancel_callback=default_cancel_callback`，而 `default_cancel_callback` 返回 `CancelResponse.REJECT`（`/opt/ros/jazzy/lib/python3.12/site-packages/rclpy/action/server.py:195-197`）。`_execute_cancel_request` 只有在回调返回 `ACCEPT` 时才调用 `goal_handle._update_state(GoalEvent.CANCEL_GOAL)`（同文件 `:402-407`）。
- `executor_node.py:104` 与 `planner_node.py:141` 的 `is_cancel_requested` 判断因此不可达；`_on_canceled` 是死路径。

**判断**

4.2 任务卡把「支持取消」列为执行器契约（`4.2.md:14`、`:44`、`:52`、`:86`），4.3 任务卡也写了「步骤边界检查 `is_cancel_requested`」（`4.3.md:37`）。实现没有接受 cancel，验收也没有用 `ros2 action cancel` 测过；归档中的「动态取消」是运行中 `config_skill(dual_arm_reset,false)`，验证的是「技能移除」而不是取消（`runs.md:446-477`）。

**修复方向**

1. 给两个 `ActionServer` 传 `cancel_callback`，返回 `CancelResponse.ACCEPT`；在 `executor_node._run_next` 的步骤边界和 `_call_skill` 的等待点检查 `is_cancel_requested`。
2. 执行器取消时，对当前技能的 goal handle 调 `cancel_goal_async()`，并在结果回调里把当前技能视为 canceled；不能只停后续技能而让当前技能继续运动。
3. 用 `ros2 action cancel /execute_skill_sequence <goal_id>` 在 `wait` 或 `pick` 中途取消，归档显示「当前技能停止、后续不执行、Result 为 canceled」。
4. 如果阶段 4 决定不做取消，必须从 `SkillContract.cancel`、4.2/4.3 验收和 PLAN 的「可取消」约束中同步删除，并补 ADR；不能保留「声明支持、实现拒绝」。

### P1-2 `single_arm_pick` 被注册表宣告可用，但 action server 不存在

**文件与证据**

- `biadapt_skill.yaml:93-106` 定义了 `single_arm_pick`，`action: /single_arm_pick`；`registry_node.py` 启动时把它放进 `/skill_set`。
- `biadapt_move_group.cpp:19-24` 只实例化 `DualArmPick/Release/Reset/Vertical/NavigateToPose/Wait`，没有 `SingleArmPickAction`；`SingleArmPickAction` 类在 `biadapt_arm_skill_action.hpp:95-108` 和 `biadapt_arm_skill_action.cpp:204-228` 存在，但未注册。
- 4.3 的失败重试运行：LLM 输出了 `single_arm_pick(composite)`，执行器 5 s 后报 `single_arm_pick is exectue failed, reason: action server unavailable`（`runs.md:624-625`），规划器随后失败（`:625`）。

**判断**

注册表是「可用技能」的唯一来源（4.2 输出第 1 条），但它宣告了一个没有服务端的技能。执行器的 `wait_for_server(5)` 只能把失败推迟 5 s，不能阻止 LLM 生成它；4.3 运行已经证明这条路径会真实发生。阶段门把它归到阶段 5（5.6），但阶段 4 的「无故障」验收仍可能被它打断。

**修复方向**

1. 在 `biadapt_move_group.cpp` 的 `main` 中实例化 `SingleArmPickAction`（哪怕仍是打桩），或从 yaml/注册表中移除 `single_arm_pick`，阶段 5（5.6）再加回。
2. 注册表启动时对每个契约做 action server 可用性检查，把「契约存在但服务端不存在」作为错误日志或健康状态，而不是静默发布。
3. 在 4.3/4.4 的验收中明确「打桩技能只验证接口，不验证物理」，避免把 `stub done` 当成能力。

### P1-10 4.3 文档与实现的前置检查/世界状态字段不一致

**文件与证据**

- `4.3.md:45`：「前置检查由 4.2 执行器真实门禁兜底（规划器不重复做逐技能前置检查）」；`4.3.md:146` 同样写「前置检查不在规划器重复实现」。实际 `planner_node.py:242` 调用 `self.skill_manage_.check_preconditions(name, effects)`，在规划阶段就检查前置条件；4.3 的「规划失败重试」正是由 `left_arm_controller_active` 前置失败触发（prompt 中的错误文本，`runs.md:604` 后的重试段）。
- `4.3.md:14/46` 写 `WorldState.msg` 有 `object_state`、`held_object`；`msg/WorldState.msg:1-4` 只有 `int32 obj_state`，没有 `held_object`，字段名也不是 `object_state`。
- `4.3.md:26/58` 写「物体位姿持续订阅」「规划器直接读原 topic」；`planner_node.py:46` 只构造 `WorldStateManage`，其订阅是 `/world_state`、`/controller_manager/activity`、`/skill_set`（`world_state_manage.py:14-26`），没有物体位姿、TF 或 `/joint_states`。

**判断**

文档把规划器描述成「只做白名单 + 参数校验」，实现却做了第三层前置检查；文档把世界状态描述成「含物体位姿/夹持状态」，实现只有一个整数。4.4 第一次规划被 `target_object_reachable` 拒绝并重试，正是第三层检查的结果；这条链路在文档里没有写，评审时容易被误判为「执行器兜底」。

**修复方向**

1. 二选一：把 `_validate_steps` 的前置检查删除，交给执行器；或保留并修改 4.3 文档为「三层校验」，同时把「规划时快照/持续动态」的语义写清。
2. `WorldState.msg` 补 `held_object`/`at_home`，或把文档字段改成实际的 `obj_state`；不要保留两套命名。
3. 如果规划器确实不订阅物体位姿，把 4.3 文档的输入清单改为实际订阅的三个 topic；把「物体位姿」归到阶段 6 的残差检测。

### P2（接口）

- `PlanAndExecute.action:13` 声明 `phase: planning/retrying/executing`，`planner_node.py:129-138` 只发 `retrying`/`executing`，没有 `planning`。
- `planner_node.py:154` 把错误追加到 `instruction_`，两次重试后 prompt 中出现两遍「上次输出错误」（`runs.md:604` 后的 user 内容），与 4.3 技术债表一致。
- `planner_node.py:193-199` 把完整 prompt/result 以 INFO 打印；不影响功能，但日志量大，且包含用户指令与上下文。
- `4.1.md:48/104` 写「六个技能」，实际 7 个 action；`4.4.md:15` 写「6 个技能 action」。文档口径需要统一。
- `contract_loader.py:24` 装载 `depends`，但规划器/执行器没有消费；`single_arm_pick` 的 `depends: [right_arm]` 不影响任何检查。
- `executor_node.py:117` 的 `index_ > len` 与 `_run_next` 的 `>=` 重复；`_abort`/`_on_canceled` 的 `self.steps_[self.index_]` 在空序列或索引到末尾时没有保护。
- `ExecuteSkillSeq.Result` 只有 `success/failed_index/failed_skill/failed_reason`，没有 4.2 输出写的「每步结果」；如果按「每步结果」验收，字段缺失。
- C++ 技能 `handleCancel` 接受 cancel，但 `executeAction` 只在入口检查 `is_canceling()`；运动过程中不检查，cancel 后仍可能 `succeed()`（`biadapt_arm_skill_action.cpp:27/72/98/135/168/191/217`）。这与 P0-2 叠加，取消在两层都不完整。

---

## 三、安全边界

### 已核实到位的部分

- 双臂速度/加速度缩放仍是 0.2（`biadapt_arm_task.cpp:14-17`），与阶段 3 一致。
- 每个技能 action 的执行入口都检查 `is_canceling()`；`SkillExecutor` 用单工作线程串行执行，避免同一时刻两条技能轨迹并发（`biadapt_skill_action_utils.hpp:20-67`）。
- `SkillExecutor` 的退出条件已修正为 `!running_ && queue_.empty()`（`biadapt_skill_action_utils.hpp:60`），4.1 评审的 N-01 已闭环；`main` 在 `spin` 返回后显式 `executor.stop()`（`biadapt_move_group.cpp:25-26`），不会再在 action 析构后访问 worker。
- 规划器对 `PlanAndExecute` 的 busy 分支、执行器对 `ExecuteSkillSeq` 的 busy 分支都返回 `success=False`，不会并发执行两条序列（`planner_node.py:68-73`、`executor_node.py:33-38`）。
- API key 只从 `DEEPSEEK_API_KEY` 读取（`llm/base.py:36-40`、`planner.yaml:9`）；`LLMConfig.api_key` 设置 `repr=False`；仓库与 git 历史中没有 `sk-` 密钥（`git log -S "sk-"` 只命中 `task-constructor` 文本）。这一项通过。
- 未发现残差检测、故障注入或执行失败后重规划的实现；阶段 6 的功能没有混入阶段 4。

### P0-2 取消不可用（同上）

执行器契约把取消列为显式要求，当前实现默认 REJECT，取消入口不存在。在 `wait` 10 s、`pick` 15 s 的运行中，用户无法中止；如果 `dual_arm_pick` 在半空夹持，无法通过 cancel 让机械臂停下。按安全边界维度，这一项不通过。

### P1-3 LLM 异常路径会让规划器永久 busy

**文件与证据**

- `planner_node.py:146-156` 的 `for i in range(self.cfg_.max_retries + 1)` 只捕获 `PlannerErr`；`self.plan()`（`:196`）可能抛出 `LLMError`、`LLMParseError`、`LLMTimeoutError`，这些不在捕获列表。
- `rclpy.action.server._execute_goal` 会捕获 execute 回调的异常、构造空 Result 并把 goal 置为 aborted（`rclpy/action/server.py` 的 `_execute_goal`），但 `PlannerNode.goal_handle_` 与 `completion_future_` 只在 `_finish` 中清空；异常路径没有调用 `_finish`。因此下一次 `/plan_and_execute` 会进入 `if self.goal_handle_:` 的 busy 分支（`planner_node.py:68-73`），在节点重启前一直拒绝。
- `deepseek.py:71-72` 的 429 分支：`_LOGGER.warning(f"request is fail, times/all:{i+1}/{attempts}", exc)` 里的 `exc` 在 429 分支没有定义；Python 3 的 `except ... as exc` 在 except 块结束后删除该名字，因此第一次遇到 429 会抛 `NameError`，而不是走重试。`deepseek.py:69` 的同类调用把 `exc` 作为 logging 参数但没有 `%` 占位符，logging 会打印内部错误（不崩溃），日志信息也不可用。
- `deepseek.py:60-81` 的 `max_retries` 同时被 `LLMConfig`（HTTP 尝试）和 `planner_node._run_next`（规划尝试）使用，两个语义共用一个值；`retry_count_` 在全部失败时等于 `max_retries + 1`，但 message 写「after {retry_count_} retries」，口径不一致。

**判断**

LLM 超时/非 JSON/429 是阶段 4 的正常外部失败，不应让规划器进入不可恢复状态。当前代码在「规划校验失败」路径上有重试，但在「LLM 调用失败」路径上没有兜底；`LLMParseError` 的设计意图是「交上层 schema 重试」（`4.3.md:119`），实现没有接住。

**修复方向**

1. 在 `_run_next` 中捕获 `LLMError`，转成 `PlannerErr` 或直接 `_abort`；`_abort` 负责清 `goal_handle_`/`completion_future_`，确保下一次 goal 不被 busy 卡住。
2. 修 429 分支：去掉未定义的 `exc`，用 `resp.status_code` 记录；`_LOGGER.warning` 用 `%s` 占位符或 f-string，不要传多余参数。
3. 把「规划重试次数」与「HTTP 重试次数」拆成两个配置项；`retry_count_` 的口径与 message 对齐。
4. 补三条测试：无 key（启动失败）、超时（重试后 abort）、非 JSON（带错误重试）；归档异常类型与耗时。

### P1-2 `single_arm_pick` 不可用（同上）

从安全边界看，注册表把不可执行的技能暴露给 LLM，等于给规划器一个「必然失败」的动作；执行器要等 5 s 才报错，期间序列被占用。至少在阶段 4 关闭前应把该技能从 `/skill_set` 移除，或注册打桩 server，避免「无故障」验收被一个已知缺失的服务端打断。

### P1-6 FJT 等待无超时（同上）

`get()` 没有超时是阶段 3 红队 P-3-4 的同类问题；阶段 4 的 4.1 任务卡再次要求「wait() 加超时」，代码仍未加。当前 4.4 的失败是 `plan()` 返回 false，没有触发挂死；但「控制器不响应」场景没有测试，不能判安全边界通过。

### 其他安全项

- `WaitAction` 用 `std::this_thread::sleep_for` 阻塞 `SkillExecutor` 的唯一工作线程；`wait` 最长 10 s，期间其他技能 goal 排队。由于执行器串行发送，这不是并发安全问题，但 cancel 不可用时用户无法打断 10 s 等待。
- `SkillActionBase::handleCancel` 接受 cancel 后没有在 `executeAction` 的运动循环中检查；如果将来 Python 层接上 cancel，C++ 层仍可能「cancel 后 succeed」。
- `moveDualArmToPose` 的 `RCLCPP_INFO(LOGGER, "dual arm lift done")` 对所有命名位姿都打印（`biadapt_arm_task.cpp:149`），日志不能区分 pick/vertical/reset；4.4 的失败定位依赖 move_group 日志，技能层日志不足以复盘。

---

## 四、可复现性

### P0-1 4.4 归档与原始日志不一致（同上）

这是本阶段最严重的可复现性问题：`runs.md` 的 `# 4.4` 记录了三段，但第三段在 `dual_arm_vertical up` 请求处截断（`runs.md:1024-1028`），原始日志在同一秒记录 `moveDualLift failed`（`python3_105166...:34`）。4.4 复核依据用户口述「3 次已执行均正常」判过（`.myfile/queryAndAnswerAfterTask.md` 的 4.4 复核段），与原始日志矛盾。没有归档证据的验收不通过（`AGENTS.md` 三.4）。

### P1-11 4.4 归档拼接两次会话

`runs.md` 的 4.4「序列」执行时间戳是 1797045876-1797045899（11:24 会话），「禁用」是 1797046021-1797046031（同一 11:24 会话），「恢复」是 1797046413（11:32 会话，`runs.md:1024`）。11:32 会话的 `run.launch.py` 同时启动 Gazebo/move_group（`/root/.ros/log/2026-12-12-11-32-04-400963-localhost-105246/launch.log:1-9`），11:24 会话只有 orchestrator 三节点（`runs.md:627-635` 只显示 orchestrator launch）。两次会话的世界状态、物体位置、夹爪状态没有记录，归档不能证明三段是同一初始条件。

### P1-7 4.1 的验收项与代码不一致

- plan 缓存：`biadapt_arm_task.cpp:84-96` 每次 `moveDualArmToPose` 都重新 `plan()`；4.1 任务卡验收第 7 条要求「plan 一次、缓存、重复 execute」（`4.1.md:54`），4.1 任务卡自己也承认「plan 缓存未用」（`4.1.md:44`）。
- effort 限幅：`closeGripper`/`openGripper` 仍写死 `0.2/-0.2`（`biadapt_arm_task.cpp:191/201`）；4.1 输出要求「effort 应用层限幅」（`4.1.md:88`），评审 C-06 接受为技术债，但 4.1 仍标完成。
- `use_sim_time`：`orchestrator.launch.py:13-36` 没有声明/传递 `use_sim_time`，三个节点用默认值；4.1 验收第 8 条要求「所有 launch 与节点使用同一 `use_sim_time`」（`4.1.md:55`）。
- 验收第 1 条写「六个技能均能被独立触发」（`4.1.md:48`），实际 7 个 action，`single_arm_pick` 没有 server；4.1 runs 只覆盖 `pick/vertical/release/reset/navigate`（`runs.md:314-323`、`runs.md:329-350`），`wait` 在 4.4 间接覆盖，`single_arm_pick` 从未独立触发。

### P1-8 4.2 取消验收缺少实测

4.2 验收第 5 条要求「取消执行：执行中途取消，执行器停止后续技能，返回已取消」（`4.2.md:52`）。归档的「动态取消」实际命令是 `config_skill(dual_arm_reset,false)`（`runs.md:446-448`），结果错误是 `not support skill name dual_arm_reset`（`runs.md:470`），验证的是「技能移除」，不是 cancel。没有 `ros2 action cancel` 的记录，也没有「当前技能是否停止」的记录。

### P1-9 LLM 输出的可复现性不足

- `planner.yaml:3` 的 `model: deepseek-chat` 是供应商的模型别名，配置中没有固定版本；`DeepSeekClient` 只取 `choices[0].message.content`（`deepseek.py:84-89`），丢弃响应中的 `model`、`id`、`created`、`usage`。归档只有 prompt/result，无法证明同一请求在一段时间后仍由同一模型版本生成。
- `temperature: 0.1`（`planner.yaml:5`）符合 D34 的「0~0.1」，但不是 0；没有 seed 参数；同一指令在 4.4 两次会话中第一次都生成了缺少 `navigate_to_pose` 的计划，靠重试才通过（`runs.md:762` 之前的重试提示、11:32 会话 `python3_105168...:61-126` 的两次 prompt）。这说明输出分布仍会影响验收。
- few-shot 有 3 个示例（`planner_node.py:210-216`），但示例 1 含打桩 `navigate_to_pose`；LLM 仍会在 `obj_state=0` 时省略它，靠规划器前置检查 + 重试修正。示例没有写出「obj_state=0 先 navigate」的状态约束。
- 原始日志没有 LLM 响应时间/HTTP 状态/重试次数；只有 prompt/result。`LLMParseError`、`LLMTimeoutError`、429 三条错误路径在归档中都没有运行记录（4.3 任务卡 `4.3.md:129` 要求三种错误有明确异常，但只有代码，没有运行证据）。

### P2（可复现性）

- `orchestrator.launch.py` 不设 `use_sim_time`；三个节点使用 wall time，而系统其他节点默认 `use_sim_time=True`（`run.launch.py:20-21`、`move_group.launch.py:13-15`）。当前代码不依赖时间戳，影响小；但验收第 8 条要求统一。
- 三个 Python 节点的 `main` 仍用 `rclpy.shutdown()`（`executor_node.py:178`、`planner_node.py:269`、`registry_node.py:51`）；4.2 评审 E-02 接受「Ctrl+C 属人工」，但退出时会打印 `RCLError`，归档里 10:52 会话的三个进程都是 exit code 1（`/root/.ros/log/2026-12-12-10-52-40.../launch.log:6-8`）。
- `4.3.md:14` 的 `_update_state` 与实际方法 `update_effect` 名称不一致；`4.3.md:46` 的 `object_state` 与实际 `obj_state` 不一致。文档复现会找不到方法/字段。
- `PLAN.md:74` 仍写「阶段 4 静态快照」，实现与 4.3 任务卡是「持续动态」；两份文档对同一契约给出不同更新方式。
- 4.4 任务卡输入写 6 个技能 action（`4.4.md:15`），实际 7 个；4.4 复核段记录 `Wait.action` 从字符串改为 `float64`，DECISIONS 没有对应变更单（`4.4.md:31` 要求按变更单处理）。若该修改发生在 4.4，则越过 4.4 边界；若发生在 4.1，则应在 4.1 的收尾记录。

---

## 五、阶段目标偏离

### 未发现超范围实现

- 全仓搜索 `residual`、`残差`、`fault`、`故障注入`，阶段 4 代码中没有残差检测、故障注入、执行失败后重规划的实现；`grep` 只命中 `4.3.md` 的「阶段 6 加残差修正」文字与 `llm/` 的 `base` 文件名。
- `_on_exec_result`（`planner_node.py:178-186`）在执行失败时只 `_abort`，不重规划；这是阶段 4「无故障」的正确边界，阶段 6 才需要重规划。
- `PlanAndExecute` 的 `context_json`/`failed_index`/`failed_skill` 是为阶段 6/7 预留的接口字段（`PlanAndExecute.action:3/9-10`），没有对应的故障逻辑；这属于接口设计，不是超范围功能。
- D30 把「搬到 B 台」改为「举高放下」，D36 把关键路径收敛为单物体 + `setNamedTarget`；4.4 的运行确实是「举高/降低」而不是跨台搬运，与 D30 一致。
- `dual_arm_pick` 的 `setNamedTarget` 路径没有引入 IK 关键路径；D36 的「多物体 + setPoseTarget 为可选进阶」没有压阶段 4 验收，符合范围。

### 验收漏项

1. **PLAN 阶段 4 的「重复 ≥3 次」没有达成。** `PLAN.md:76` 要求「自然语言指令自动规划执行成功，重复 ≥3 次」。原始日志显示两次会话各有两个成功段、第三个「恢复」段失败（`python3_100022...:34`、`python3_105166...:34`）；归档只保留成功段和失败前的截断（`runs.md:1024-1028`）。按「同一穿插指令成功 3 次」口径，只有 2 次成功，未达标。
2. **4.2 验收第 5 条「取消」没有实测。** 见 P0-2/P1-8。
3. **4.3 验收第 4 条「≥3 次」在 4.3 内没有归档。** 4.3 的 `runs.md` 只有 1 次成功 + 1 次重试失败（`runs.md:540-625`）；4.3 复核用「已多次测试，不重复归档」放行，但 4.4 的第三次失败说明「多次」并没有全部成功。
4. **4.4 验收第 2 条「恢复后重新包含 wait」只在计划层成立。** 11:32 会话的「恢复」计划确实包含 `wait 1.0/2.0`（`runs.md:994-1006`），但执行在第一个 `vertical up` 就失败；这一条按「输出」可以算成立，按「执行成功」不成立，归档没有区分两者。
5. **4.3 验收第 5 条「禁用 dual_arm_pick 后重规划」没有按原对象测。** 4.4 禁用的是 `wait`（`runs.md:779-795`），不是 `dual_arm_pick`；4.3 的「dual_arm_pick → single_arm_pick」故障切换验证推到阶段 6（单臂正常实现归阶段 5）（`4.3.md:54`）。「技能移除」机制本身验证过，但 4.3 指定的对象没有覆盖。
6. **4.1 的多项验收在「技术债接受」后仍被算作完成。** plan 缓存（`4.1.md:54`）、effort 限幅（`4.1.md:88`）、FJT 超时（`4.1.md:90`）、`use_sim_time`（`4.1.md:55`）、七个技能独立触发（`4.1.md:48`）均未达成；4.1 最终复核以「接受/记录」关闭，`TASKS.md:40` 标完成。按 `ANSWER-REVIEW.md:9` 的「任一不满足即不通过」，4.1 的「已完成」至少应改为「有条件完成」，并在阶段门前提检查中列为不稳定项。

### 阶段门自身

- `STAGE4-GATE.md:76-82` 的 5 道闭卷题只有题目，没有答案；`STAGE4-GATE.md:88-94` 的 5 项通过条件全部未勾选。`STAGE4-GATE.md:84-86` 写「待红队 subagent 评审后写入」，本文件是红队输入，不是阶段门完成。
- `STAGE4-GATE.md:58` 写「阶段 5 与阶段 6 的硬前提有 3 项不满足……均不阻塞阶段 4 关门」；其中 `single_arm_pick action server` 已经在阶段 4 的 4.3 运行中造成真实失败（`runs.md:624-625`），把它完全归到阶段 5（5.6）会让阶段 4 的「无故障」验收保留一个已知会失败的技能。归属可以保留，但阶段 4 的 `/skill_set` 不应继续宣告它可用。
- `STAGE4-GATE.md:67` 的技术债写「`released_object` → `OBJ_INIT`（应为 `OBJ_REACHABLE`）」，与代码 `skill_manage.py:86-87` 的 `released_object → OBJ_REACHABLE` 相反；这条债的现状描述错误，阶段 5（5.3）若按它修会改错方向。真实问题是 `released_object` 前置条件是 stub、`move_away_object` 无 handler、`navigate` 可重置 HANDLING。
- `TASKS.md:41-43` 的 4.2/4.3/4.4 全部「已完成」，与 4.4 的失败、4.2 的 cancel 缺测、4.3 的 `single_arm_pick` 失败不一致。任务状态是唯一事实源（`TASKS.md:3`），当前状态不能作为阶段门通过依据。

---

## 六、重审条件

以下 P0 项闭环后可重审；任一项不做，结论保持「补充后重审」，其中 P0-1 不修则 4.4 转为「不通过」。

**P0-1 4.4 三次连续成功并完整归档**

- 修空夹自碰：SRDF 增加左右手指 `disable_collisions` 或空夹保持开口；`closeGripper` 增加位置/物体判据；`dual_arm_pick` 空夹返回失败。
- 同一会话内连续跑 3 次同一穿插指令，记录每次 `/plan_and_execute` 的 Result、执行器逐步日志、失败原因；失败也归档，不得截断。
- 验收：归档中能直接读出「第 n 次：成功/失败 + 失败步骤 + 原因」；三次结果与原始日志一致。

**P0-2 取消链路**

- 给 executor/planner 的 `ActionServer` 传接受 cancel 的回调；执行器取消当前技能 goal，步骤边界停止后续。
- 验收：`ros2 action cancel /execute_skill_sequence <goal_id>` 在 `wait` 或 `pick` 中途执行，归档显示当前技能停止、后续未执行、Result 为 canceled；若决定不做，补 ADR 并从契约/验收中删除「可取消」。

**P0-3 世界状态与语义门禁**

- 建状态转移表；`navigate_to_pose` 打桩效果置空或物理实现；`pick` 增加 `not holding_object`；`release` 增加 `holding_object`；`released_object` 用真实状态；`move_away_object` 补 handler 或删除。
- 补物体位姿/夹持位置/掉落阈值；阶段 4 pre-mortem 的 `RISKS.md:60` 约束必须闭环。
- 验收：同一计划内 `release → pick` 能通过规划与执行；持物状态下 `pick` 被拒绝；`reset` 在持物时被拒绝；归档包含物体位姿或夹持位置记录。

**P0-4 阶段门补齐**

- 回答 `STAGE4-GATE.md:76-82` 的 5 题；勾选 `STAGE4-GATE.md:88-94` 的 5 项；修正 4.4 状态与 4.1 的「有条件完成」。
- 验收：阶段门文件无未答题、无未勾选项；4.4 的失败/重跑记录与 `TASKS.md` 一致。

**P1（可下阶段，但需记录归属）**

- P1-1 空夹判据与 SRDF 自碰。
- P1-2 `single_arm_pick` 注册或从 `/skill_set` 移除。
- P1-3 LLM 异常路径与 429 修复。
- P1-4 `released_object`/`move_away_object` 状态修复。
- P1-5 对象命名统一。
- P1-6 FJT 等待超时。
- P1-7 4.1 的 plan 缓存/effort 限幅/`use_sim_time` 收尾或正式记债。
- P1-8 4.2 cancel 实测。
- P1-9 模型版本/响应元数据记录。
- P1-10 4.3 文档与实现一致。
- P1-11 4.4 归档同会话、保留失败。

---

## 七、盲区结论

以下内容在工作区内没有可核对的原始材料，或只有整理后的转述；本评审不把它们当作「不存在」，但也不能据此判通过。

- **物体位姿与掉落判据**：代码中没有 `/model/.../pose`、TF 或物体位姿订阅；`runs.md` 没有物体位姿、夹持位置、接触力或掉落阈值。4.4 的「执行成功」只证明技能 action 返回 success，不证明物体仍在夹爪里。
- **4.4 第三次失败的完整原因链**：原始日志能证明失败点是 `dual_arm_vertical up` 的 `CheckStartStateCollision`，接触对是左右手指；但「第二次 `pick` 是否把物体掉在半空」「第三次 `pick` 是否空夹」只能从自碰推断，没有物体位姿/夹爪位置数据。结论标注为推断。
- **取消行为**：没有 `ros2 action cancel` 的运行记录；按代码与 `rclpy` 默认回调判断为不可用，但没有实测视频/日志。
- **LLM 错误路径**：没有无 key、超时、非 JSON、429 的运行记录；代码中的异常类型存在，但 `NameError`/busy 残留是按代码与 `rclpy` 源码推断，未实测。
- **模型版本**：`deepseek-chat` 是未固定版本的别名，客户端不记录响应 `model`/`id`；无法证明归档中的计划由哪一版模型生成。
- **4.1 的 plan 缓存/重复 execute**：代码没有缓存；归档没有「同一 plan 重复 execute ≥3 次」的记录。
- **4.2 的完整硬编码序列**：4.2 归档的正常执行只有 `navigate → pick`；`pick → vertical → release → reset` 的完整成功序列没有单独记录（4.1 的多次运行是逐 action，4.2 的 release→reset 在禁用场景被拒绝）。
- **阶段门闭卷 5 题**：`STAGE4-GATE.md:76-82` 只有题目，没有答案；Q&A 记录里也没有这 5 题。
- **4.4 的同一会话连续性**：`runs.md` 的 4.4 三段来自 11:24 与 11:32 两次会话；没有一次会话内完整的三段记录。
- **`/controller_manager/activity` 的 publisher QoS**：订阅端是 transient local，运行日志显示列表被填充；publisher 在 ros2_control 二进制内，本仓库没有配置可逐行核对。
- **`single_arm_pick` 的物理实现**：C++ 是 `stub done`，没有夹取动作；阶段 5（5.6）的「单臂夹把手」没有阶段 4 证据。

---

## 八、评审边界

- 未运行仿真，未修改任何业务代码；本文件是唯一写入。
- 未采信 Q&A 记录中的「已多次测试」「均正常」作为物理证据；涉及运行结果的判断以 `runs.md` 与 `/root/.ros/log/2026-12-12-*` 原始日志为准，两者冲突时以原始日志为准并记录冲突。
- 未把「没看到」当作「不存在」：对没有读到的代码路径标注「未找到」，对只能从代码推导的结论标注「推断」。
- 未做手算 FK/IK、接触力或轨迹时长推断；物理结论只引用日志、模型文件与代码。
