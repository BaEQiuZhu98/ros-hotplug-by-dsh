# 阶段 3 红队评审（独立复核）

评审时间：2026-12-05。评审方式：独立通读文档、代码与工作区日志，不采信转述；未运行仿真，不做手算 FK 推断。

文件路径说明：任务指定的 `doc/gates/GATE-3.md` 在工作区不存在，阶段门设计实际位于 `doc/stage/STAGE3-GATE.md`。本评审以该文件为准，路径不一致本身记入第五节。

证据来源：

- 文档：`doc/PLAN.md`、`doc/TASKS.md`、`doc/DECISIONS.md`、`doc/RISKS.md`、`doc/ANSWER-REVIEW.md`、`doc/tasks/3.1~3.4.md`、`doc/stage/STAGE3-GATE.md`。
- 答题与批复记录：`.myfile/queryAndAnswerAfterTask.md`（含 3.1~3.4 的答题、批复、三句话复盘）。
- 代码：`biadapt_ws/src/biadapt_description/`（urdf、config、launch、maps）、`biadapt_move_group/`、`biadapt_moveit_config/`。
- 日志：`.myfile/log/20261204134106.log` 至 `20261204142226.log`（工作区内阶段 3 的运行日志只有 2026-12-04 这一批）。

---

## 结论

**补充后重审。**

依据：

1. PLAN 的阶段 3 验收是「双臂抬起托盘移动到目标位」。实际执行是原地夹持后上移 0.05 m、再下移回原位，没有水平搬移，也没有任何目标位坐标。阶段门设计把这一点列为「盲区 1」，只提出问题，没有结论。
2. 「托盘不掉」没有量化证据。日志只有 `dual arm lift done`；代码只等两个 FollowJointTrajectory goal 结束，不校验 result（`biadpt_move_two_arm_task.cpp:120-131`）；物体位姿、接触力、掉落检测、失败判据全部未记录。肉眼观察之外的证据为零。
3. 物理参数与文档互相矛盾：物体质量文档 0.02 kg、模型 0.01 kg（`biadapt_world.xacro.sdf:92`）；文档写「惯量手填」、模型用 `<inertial auto="true">`；文档质心 0.0575 m 与几何不符；手指质量 0.0001 kg。
4. 阶段门自身没有闭环：通过条件 5 项全部未勾选，闭卷排错 5 题无答案，红队 4 条盲区只有问题没有结论（`STAGE3-GATE.md:84-90`）。
5. 阶段 3 的抓取只在临时改动过的世界里成立：桌高改到 0.6 m、桌子移到 (0.4, 0)、障碍墙注释掉，地图未重建。3.1 文档自己算出最终世界的 0.4 m 桌高不可达。这次场景切换没有 ADR，也没有任务归属。

方向性能力未被否定：R1 的核心不确定性（双臂摩擦夹持能否抬起物体）有 4 次完整运行记录；控制器名、话题名、action 名、group 名在代码与配置之间一致；接触非吸附（D10）在实现中成立。因此判「补充后重审」，不判「不通过」。

前置条件：若团队确认「原地上下 0.05 m」就是本阶段要交付的「搬移」，需要先补一条 ADR 并同步 PLAN；否则第一节的「移动到目标位」缺失构成目标缩水，结论转为「不通过」。

---

## 一、模型与物理正确性

### 证据

已核实一致的部分：

- 关节树完整：`base_footprint → base_link → torso_link → {head_link, laser_base_link, 左右臂}`，臂内 `base_link → base_link_inertia → shoulder → upper_arm → forearm → wrist_1/2/3 → tool0 → gripper_base → finger_l/finger_r`。
- 臂基座离地一致：`base_link` 离地 0.135 m（`BiAdaptRobot.xacro:47` 的 `above_ground`），`torso_link` 再高 0.46 m（`BiAdaptRobot.xacro:57` 的 `base_size_height/2 + torso_size_height/2`），臂挂载再高 0.2 m（`BiAdaptRobot.xacro:120/128`），合计离地 0.795 m，与 `tasks/3.1.md:19` 一致。
- 夹爪几何对称：两指 origin `±(0.03+0.04/2)=±0.05`，axis 分别为 `+x`/`-x`，无 mimic（`arm.xacro:103-117`）。闭合方向一致，代码对四指统一发 `+0.2` 合拢在几何上成立。
- 抓取高度自洽：左/右 tool0 相对 base_link 的 z 为 0.577/0.581（`tasks/3.1.md:81-82`），加上 base_link 离地 0.135，得到离地 0.712/0.716 m；物体边缘中心离地 0.6+0.1+0.01=0.71 m。两者吻合（推断：由 3.1 实测值与 URDF 尺寸相加，未做 FK 计算）。
- 静态夹持余量：物体 0.01 kg，重力 0.098 N；两侧各 0.2 N、mu=1.0，摩擦容量 0.4 N，静态余量约 4 倍（推断，未实测）。

问题：

**P-1-1 手指质量 0.0001 kg，与 effort 标定叙述不自洽**

- `arm.xacro:42` `gripper_mass=0.0001`（0.1 g），惯量按该质量计算（`arm.xacro:66-70`）。D24 写「重力由 effort 顶住（实测 5.0 / -5.0 可顶回）」（`DECISIONS.md:149`）。0.1 g 手指的重力约 0.001 N，5 N 是其 5000 倍；「5 N 顶住重力」这句话在物理上不成立，标定结论因此没有意义。
- 物体 0.01 kg 与手指 0.0001 kg 的质量比是 100:1，接触求解的数值稳定性会受质量比影响，而这一风险没有任何记录。

**P-1-2 物体质量与文档不一致**

- 模型 `cube_mass=0.01`（`biadapt_world.xacro.sdf:92`）。
- D25 写「质量 0.02kg」（`DECISIONS.md:153`）；`tasks/3.1.md:97` 写 0.02 kg；`tasks/3.4.md:17` 写 0.02 kg；`.myfile/queryAndAnswerAfterTask.md` 的 3.2 批复也按 0.02 kg 计算。这四处口径 0.02，模型实际 0.01。按几何体积 0.003056 m³ 计算，0.01 kg 对应密度约 3.3 kg/m³。

**P-1-3 文档质心与几何不符**

- `DECISIONS.md:153` 与 `tasks/3.1.md:97` 写质心 (0, 0, 0.0575)。
- 模型用 `<inertial auto="true">`（`biadapt_world.xacro.sdf:208-210`），质心由碰撞几何自动计算。按各块体积加权：底座 0.001 m³ 中心 z=0.05、边缘 0.0018 m³ 中心 z=0.11、把手 1.28e-4 m³ 中心 z=0.16、顶部 1.28e-4 m³ 中心 z=0.21，质心 z≈0.0966 m，与 0.0575 不符（推断，未读 Gazebo 内部惯性输出）。

**P-1-4 「惯量手填」与模型实现矛盾**

- `tasks/3.4.md:17` 写物体「惯量手填」。模型实际是 `<inertial auto="true">`，惯量由碰撞几何自动生成，没有任何手填值。3.4 的输出项「物体物理核对结论（惯量、摩擦）」（`tasks/3.4.md:26`）因此既无核对对象，也无核对结果。

**P-1-5 夹持力上限与标定缺失**

- finger joint 的 `limit effort=20`（`arm.xacro:109/116`）；3.2 实测用 5.0 N（`tasks/3.2.md:69`）；3.4 状态机固定用 0.2 N（`biadpt_move_two_arm_task.cpp:84/91`）。三个数字没有标定关系，也没有「最小能夹住、不压坏」的记录。`STAGE3-GATE.md:59` 已把「effort 标定结论未记录」列为技术债，但 `tasks/3.4.md:44` 的验收第 4 条仍写着「effort 值标定合理」，该条实际未达成。

**P-1-6 接触参数（刚度、阻尼）未调、未记录**

- 手指关节是 prismatic + forward_command_controller 直发 effort，URDF 里没有 `<dynamics damping/friction>`（`arm.xacro:103-117`）。RISKS 的阶段 3 pre-mortem 明确要求「接触参数（摩擦、刚度、阻尼）单独小步调」（`RISKS.md:29`），工作区没有对应的调整记录或对照数据。

### 判断

模型能跑，运动链、夹爪几何、抓取高度自洽；但「模型与物理正确性」不能判为已核对：质量、质心、惯量三处文档与模型不一致，手指质量数量级错误，夹持力无标定，接触参数无记录。这些不是文档笔误级别的问题，它们直接决定「接触夹持可复现」这一验收是否成立。

### 建议

1. 手指质量改为真实量级（0.02~0.05 kg）并按该质量重算惯量；重做 effort 标定，记录「手指质量、物体质量、mu、所需最小夹持力、实际使用值、余量」。
2. 物体质量二选一后同步到 D25、3.1、3.4 与 Q&A 批复；质心用实测或几何计算值替换 0.0575。
3. 惯量策略二选一：保留 `auto` 并在文档中写「由碰撞几何自动计算，值见 `gz model -m cube` 输出」，或改手填并给出数值。两者都要留下核对记录。
4. 明确夹持力上限（应用层限幅），并把 0.2 N 的来源写成标定表。

---

## 二、接口与话题一致性

### 证据

已核实一致的部分：

- 控制器名一致：`left_arm_controller`、`right_arm_controller` 与 4 个 `*_gripper_finger_*_controller` 在 `config/biadapt_controller.yaml:11-27`、`gazebo.launch.py:63-75`、`moveit_controllers.yaml:11-13`、代码 `biadpt_move_two_arm_task.cpp:19-24` 中完全一致。
- action 名一致：MoveIt 侧 `action_ns: follow_joint_trajectory` + controller 名，与代码直发的 `/left_arm_controller/follow_joint_trajectory`、`/right_arm_controller/follow_joint_trajectory`（`biadpt_move_two_arm_task.cpp:107-110`）一致。
- 夹爪话题一致：`forward_command_controller` 的 `~/commands` + `interface_name: effort`，代码发 `/<controller>/commands`（`biadpt_move_two_arm_task.cpp:24`），与 `tasks/3.2.md:63` 的示例一致。
- planning group 名一致：SRDF 的 `left_arm_group`/`right_arm_group`（`biadpt.srdf.xacro:5/29`）、`kinematics.yaml:1/5`、代码 `MoveGroupInterface(node, "left_arm_group")`（`biadpt_move_two_arm_task.cpp:12`）三处一致。
- group_state 生成名一致：SRDF 宏生成 `${prefix}_${state_name}_state`（`biadpt.base.xacro:5`），即 `left_init_state` 等，与代码 `setNamedTarget("left_init_state")`、`setNamedTarget("left_" + state)`（`biadpt_move_two_arm_task.cpp:32/98`）一致。

问题：

**P-2-1 3.3 文档写的 group 名与 chain 起点与实现不符**

- `tasks/3.3.md:22` 写「两个 manipulator group：`left_arm` / `right_arm`（chain base_link → tool0）」，`tasks/3.3.md:50` 写 chain `left_base_link → left_tool0`。实现与 SRDF 用 `left_arm_group`/`right_arm_group`。按文档输入 group 名会直接找不到规划组。

**P-2-2 3.3 文档写的 group_state 名与实现不符**

- `tasks/3.3.md:52` 写 group_state `home`。实现是 `init`/`no_touch`/`touch`/`touch_up` 各左右一套（`biadpt.srdf.xacro:8-51`），3.4 文档写的也是这四个（`tasks/3.4.md:20`）。两份任务文档对同一对象给出不同的名字。

**P-2-3 IK 求解器文档写 `ur_kinematics`，实现用 `pick_ik`，且没有 ADR**

- `tasks/3.3.md:23` 与 `:57` 写 `ur_kinematics` / `ur_kinematics/UR3KinematicsPlugin`；`kinematics.yaml:2/6` 实际是 `pick_ik/PickIkPlugin`；`STAGE3-GATE.md:34` 承认「本机无 ur_kinematics」。`DECISIONS.md` D1~D26 中没有这条替换决策。3.4 文档输入写「3.3 的 MoveIt2（双臂 group + pick_ik）」（`tasks/3.4.md:19`），与 3.3 文档直接矛盾。

**P-2-4 3.2 批复中的 effort 符号结论与 URDF、代码不一致**

- 批复写「要让两指同向合拢，`finger_l` 发 `+5.0`、`finger_r` 发 `-5.0`」（`.myfile/queryAndAnswerAfterTask.md` 3.2 批复第 4 题）。URDF 中 `finger_r` 的 axis 是 `-x`（`arm.xacro:115`），正 effort 沿 `-x` 即向中心合拢；代码对四指统一发 `+0.2` 合拢（`biadpt_move_two_arm_task.cpp:88-93`）。代码与 URDF 一致，批复的错误在于把「轴方向相反」当成了「命令值要反号」。3.4 的代码审查段已自行纠正，但 3.2 批复正文仍是错的。

**P-2-5 文件名与包名拼写不一致，存在废弃配置残留**

- `biadapt_moveit_config/srdf/biadpt.srdf.xacro` 与 `srdf/biadpt.base.xacro` 的文件名是 `biadpt`，包名与 launch 里的 `robot_name` 是 `biadapt`。launch 里显式写路径所以能跑，第三方按包名推断文件名会找不到。
- `moveit.launch.py:35` 仍声明 `MoveGroup/ExecuteTaskSolutionCapability`（MTC 能力）。D26 已放弃 MTC，此配置属于废弃残留，会让能力列表与实际方案不一致。

**P-2-6 任务状态与任务文件内部状态不一致**

- `TASKS.md:15` 阶段 2 标「进行中」，而 2.1~2.5 全为「已完成」。
- `TASKS.md:25` 阶段 3 标题没有状态标注，3.1~3.4 全为「已完成」。
- `tasks/3.3.md:84-88`、`tasks/3.4.md:86-90` 的 DoD 四项全部未勾选；`tasks/3.1.md` 没有 DoD 章节。

### 判断

运行时接口（控制器/话题/action/group）一致，这是本阶段做得最扎实的部分。不一致集中在文档层：group 名、group_state 名、IK 求解器三个关键标识符在任务文档与实现之间对不上，且 3.3 与 3.4 两份文档互相矛盾。第三方按任务文档复现会直接失败。

### 建议

1. 以代码为准改 3.3 文档：`left_arm_group`/`right_arm_group`、chain 起点 `left_base_link`/`right_base_link`、group_state 四个名字、IK 求解器 `pick_ik`。
2. 补一条 ADR：`ur_kinematics` → `pick_ik` 的背景、备选、后果，或直接把 D 编号挂到 D26 之后。
3. 修 3.2 批复第 4 题的符号结论，避免后续按「反号」实现。
4. 统一文件名 `biadpt` → `biadapt`，删除 `ExecuteTaskSolutionCapability`。

---

## 三、安全边界

### 证据

**P-3-1 规划场景里没有桌子与物体，MoveIt 只避自碰**

- 全仓搜索 `planning_scene`、`CollisionObject`、`applyCollisionObjects` 无结果；move_group 日志明确 `No 3D sensor plugin(s) defined for octomap updates`（`.myfile/log/20261204142029.log:44`），Octomap 也未配置分辨率（同文件 `:43`）。
- 结论：规划器看到的场景只有机器人自身。桌子、物体、地面都不在碰撞模型里，臂的轨迹是否扫到桌子、是否压到物体，规划阶段完全不知道；当前能避开只是手调位姿的结果。

**P-3-2 默认初始位姿自碰，用换位姿规避，根因未解**

- SRDF 的 `init` 是全 0（`biadpt.srdf.xacro:8-12`）。`STAGE3-GATE.md:64` 自认「初始位姿夹爪碰底盘（用 no_touch 规避），根因未解」。这是默认姿态的安全边界问题：任何一次「先回 init」都会回到自碰姿态，而 `run()` 的第一步就是回 `left_init_state`（`biadpt_move_two_arm_task.cpp:32-35`）。
- 规划起点处于自碰状态时，`CheckStartStateCollision` 本应拒绝；日志中该步显示 `Goal constraints are already satisfied`（`.myfile/log/20261204142029.log:518`），等于跳过了碰撞校验。

**P-3-3 夹爪开环控制，无上限、无反馈、无滑脱检测**

- `publishCloseGripper` 固定发 0.2 N（`biadpt_move_two_arm_task.cpp:88-93`），无最大 effort 限幅；`forward_command_controller` 本身也不提供夹持力上限。
- 夹持后仅 `sleep(500ms)`（同文件 `:55`）就进入上移，不读 `/joint_states` 判断手指是否到接触、是否夹住。`STAGE3-GATE.md:60` 自认「无法判断真夹住/滑脱」。
- 物体若在半空滑脱，状态机仍会执行下移、松爪、回位，没有任何中止或保护动作。

**P-3-4 失败路径未处理**

- `liftDualArm` 在任一臂 `plan()` 失败时直接 `return`（`biadpt_move_two_arm_task.cpp:99-105`），`run()` 继续执行下移与松爪，可能把仍被夹住的物体在半空松开。
- 两个 goal 发完后 `left_result.wait(); right_result.wait();`（同文件 `:126-129`）没有超时，也没有读取 result 判断 SUCCESS/ABORTED；控制器不响应时进程直接挂死。工作区日志里有实际证据：`MoveGroupInterface::move() failed or timeout reached`（`.myfile/log/20261204134119.log:31`、`20261204135701.log:30`），随后 5 s 未响应 SIGINT、又一个 10 s 未响应 SIGTERM，最终 SIGKILL（同文件 `:38-39`）。
- 节点启动后立即执行 `task.run()`（`biadpt_move_group.cpp:18-19`），不等待 move_group/action server 就绪。上述失败日志与这一启动竞争一致。

**P-3-5 已具备的安全项**

- 双臂速度/加速度缩放都设为 0.2（`biadpt_move_two_arm_task.cpp:14-17`），方向正确。
- 规划级加速度上限 5.0 rad/s²（`joint_limits.yaml:4` 等），数值明确。
- 接触非吸附，未使用 attach/weld（全仓无匹配），符合 D10。

**P-3-6 手臂外伸不在导航 footprint 内**

- costmap 的 footprint 是底盘矩形 0.6×0.8（`nav2.yaml:206/244`），不含双臂与夹爪。阶段 3 不导航所以不触发；阶段 4 的「导航到桌边 + 抓取」会重新暴露这个问题（阶段 2 红队 P-3-2 已提出，仍未处理）。

### 判断

速度缩放与非吸附两条底线到位。主要缺陷是：规划器对工作环境完全无感知；默认位姿自碰被换位姿掩盖；夹爪开环无反馈、无上限；失败路径既不中止也不报错，且有实际挂死日志。按「安全边界」维度，不能判为通过。

### 建议

1. 把桌子、物体作为 CollisionObject 加入规划场景（或明确记录「本阶段只允许静态位姿，不做避障」并给出隔离理由）。
2. 修 `init` 自碰：改成收拢位姿作为 SRDF 默认，或从 `no_touch` 起步。
3. 夹爪加应用层 effort 限幅；合拢后读 `/joint_states` 确认接触（手指速度归零/位置不再变化），以该条件替代 `sleep(500ms)`。
4. 给 `wait()` 加超时；`plan()` 失败时中止整条状态机而不是 `return`；`run()` 前等待 action server 与 move_group 就绪。

---

## 四、可复现性

### 证据

**P-4-1 核心判据是肉眼观察，没有量化数据**

- 3.4 的五条验收（`tasks/3.4.md:41-45`）里，「物体不掉」「水平抬起不倾斜」全部依赖目视。
- 日志能证明的只有流程跑完：`dual arm lift done` 在每次运行中出现两次（上移、下移各一次），例如 `.myfile/log/20261204142136.log:35` 与 `:44`。该日志在 `left_result.wait()/right_result.wait()` 之后无条件打印（`biadpt_move_two_arm_task.cpp:128-131`），goal 被 ABORT 也会打印。日志无法区分「夹住抬起」与「空手抬臂」。
- 没有物体位姿、没有 `/joint_states` 的手指接触状态、没有接触力、没有 `gz model -m cube` 的位姿记录。物体是否真的离桌、离桌多少、落下后是否回原位，全部无数据。

**P-4-2 复现次数没有分母，失败运行未记录**

- 工作区日志里有 4 次跑完的运行（`20261204141305`、`20261204142045`、`20261204142136`、`20261204142226`），也有 2 次失败（`20261204134119`、`20261204135701` 的 `move() failed` + SIGKILL）。任务文档只写「复现 3 次」，没有记录失败次数与失败原因，成功率因此不可计算。
- 3.4 文档没有「实测结果」章节，运行结论只存在于阶段门与技术债表里。

**P-4-3 「上移 0.05 m」和「双臂同步」都没有测量**

- 0.05 m 只出现在文档（`tasks/3.4.md:42`），代码与 SRDF 里没有对应校验。上移由两套手填关节值定义（`left_touch_up` 与 `right_touch_up` 的增量分别是 -0.18/-0.08/+0.16/-0.08/-0.08/-0.15 与 +0.19/+0.04/-0.09/+0.05/-0.03/+0.18），两臂末端位移是否等量、物体是否水平，没有任何记录。
- 「双臂同步」的唯一证据是日志里两个 goal 的完成时间差 35 ms（`20261204142029.log:679-680`），这只说明两条轨迹时长接近，不说明物体姿态。

**P-4-4 OMPL 随机性未处理**

- 规划器是 RRTConnect（`ompl_planning.yaml:12-15`），采样随机，未设 seed。
- 顺序动作全部走 `move()` 重新规划（`biadpt_move_two_arm_task.cpp:32-78`），每次运行的关节轨迹都不同。3.4 代码审查段已指出这一点，但没有处理。固定 named target 的规划通常成功率高，轨迹与接触时序仍不可逐次复现。

**P-4-5 复现需要两条命令，且节点启动即执行**

- `run.launch.py:94-123` 只 include Gazebo/robot_state_publisher/MoveIt，不含 `biadapt_move_group` 节点；要复现阶段 3 验收，需要先 `ros2 launch biadapt_description run.launch.py`，再 `ros2 launch biadapt_move_group move_group.launch.py`。任务文档没有写这套复现步骤。
- `biadapt_move_group` 节点启动即 `run()`，没有等待外部触发，也没有参数化的目标位，第三方无法只跑其中一步或改落点。

**P-4-6 验收场景与最终场景不同，且切换没有归属**

- 当前世界：桌高 `table_size_height=0.6`（`biadapt_world.xacro.sdf:89`）、桌子中心 (0.4, 0)（同文件 `:161-162`）、障碍墙被注释（同文件 `:144-154`）。git 历史显示这些改动发生在阶段 2 结束（4e45486）之后，`maps/` 目录自 2.3（b70b006）后没有新提交。
- `tasks/3.1.md:96` 把它标为「当前调试态，阶段 4 前还原」，但还原没有任务编号、没有 ADR、不在阶段门前提检查里。
- 3.1 自己算出原场景（桌高 0.4 m）不可达：垂直差 0.365 m，水平可达半径约 0.34 m，小于所需约 0.4 m（`tasks/3.1.md:45-47`）。阶段 3 的抓取只在 0.6 m 桌高下成立；最终世界若还原到 0.4 m，抓取几何需要重新设计。STAGE3-GATE 的知识抽查第 1 题问的正是「桌高调到 0.6 m 后就行了？」，没有答案。

**P-4-7 3.1 的停靠容差验收被推迟，未做**

- `tasks/3.1.md:39` 的验收第 3 条要求停靠容差 xy≤0.05 m、yaw≤5°；`tasks/3.1.md:99-101` 写「阶段 3 按固定 spawn (0,0) 做抓取，不引入导航停靠误差，留到阶段 4」。该验收项在阶段 3 内没有闭环。

**P-4-8 RTF 未量化**

- `STAGE3-GATE.md:26` 与 `:65` 都把「RTF 掉帧」列为未解决问题；`STAGE3-GATE.md:25` 的「不懂清单」第一条就是「RTF 掉帧的量化阈值是多少？」。接触瞬间的实时因子没有数据，接触仿真的时间推进质量因此不可评估。

### 判断

阶段 3 的验收不可被第三方复现：判据是目视，证据是「流程跑完」，复现次数无分母，场景与最终世界不一致，且需要两条未文档化的命令。R1 的物理结论有 4 次运行支撑，但支撑的是「流程能跑完」，不是「物体不掉」。

### 建议

1. 定义可量化的掉落判据：物体相对夹爪的位移阈值（如 >10 mm 判掉落）或物体 z 下降阈值，用 `/model/cube/pose` 或 TF 记录全程曲线；失败自动判负。
2. 至少跑 10 次，记录成功/失败次数、每次的物体最终位姿、最大倾斜角、RTF 最小值。
3. 上移量改为可测量的量：记录 tool0 位移，或直接改用笛卡尔位移指令。
4. 固定 OMPL seed，或把顺序动作改成「plan 一次、缓存、重复 execute」。
5. 把「一条命令复现」写进 3.4 文档，或给 `run.launch.py` 加 `run_task` 参数与目标位置参数。
6. 给「世界还原 + 地图重建 + 桌高拍板」建任务并挂到阶段 4 前置条件。

---

## 五、阶段目标偏离

### 证据

**P-5-1 「移动到目标位」退化为原地上下 0.05 m**

- PLAN 阶段 3 验收：「双臂抬起托盘移动到目标位，托盘不掉，接触夹持可复现」（`PLAN.md:64`）。
- 实际状态机：到位 → 夹取 → 上移 0.05 m → 睡 2 s → 下移回 `touch_state` → 松爪 → 回 `no_touch`/`init`（`biadpt_move_two_arm_task.cpp:57-78`）。全程没有水平位移，没有目标位坐标，「目标位」在代码与文档中都不存在。
- 3.4 把自己的验收第 2 条写成「搬移到目标位（上移 0.05m）」（`tasks/3.4.md:42`），用括号把「目标位」定义成 0.05 m 上移。这条改写没有 ADR 批准；D23 只去掉了带载，没有改「搬到目标位」。
- `STAGE3-GATE.md:79` 把这一点列为红队盲区 1，只提问，未给结论；通过条件第 5 项却要求「4 个盲区有结论」（`STAGE3-GATE.md:90`）。

**P-5-2 验收对象从托盘变成 10 g 组合物体，相关文档未同步**

- D25 决定把托盘换成「带边缘+把手组合物体」（`DECISIONS.md:151-156`），这是有记录的决策，本身合规。
- 但 PLAN 阶段 3 仍写「托盘」（`PLAN.md:63-64`），RISKS 的 R8 缓解措施仍写「托盘采用低重心、宽底座、高摩擦底面」（`RISKS.md:12`）。D23 声称「PLAN.md 阶段 3 目标与验收文字、RISKS.md 约束 4 同步修改」（`DECISIONS.md:142`），PLAN 实际没有改。
- 物体实际 0.01 kg、0.3 m 见方、密度约 3.3 kg/m³，接触难度远低于「托盘」。用这个物体证明的「夹持可复现」不能直接外推到 PLAN 设想的托盘。

**P-5-3 「双臂 IK」没有进入验收路径**

- PLAN 阶段 3 目标是「双臂 IK 控制」（`PLAN.md:63`）。3.3 的验收允许「RViz 拖动末端」或「compute_ik 返回解」（`tasks/3.3.md:37`），工作区没有 compute_ik 的返回解记录，也没有 3.3 的运行日志（`.myfile/log/` 只有 2026-12-04 的 3.4 运行）。
- 3.4 的整条路径用 12 个手填关节角（SRDF group_state）驱动，规划在关节空间完成，运行时不调用 IK。阶段 3 建立的能力是「固定关节位姿 + 轨迹规划 + 接触夹持」；「双臂 IK 控制」没有进入运行路径。`STAGE3-GATE.md:34` 的能力盘点写「IK 可达性分析 | pick_ik」，把插件存在当成了能力证据。

**P-5-4 阶段门自身没有闭环，不能作为通过依据**

- 通过条件 5 项全部是未勾选状态（`STAGE3-GATE.md:86-90`），末句「五项全满足，阶段 3 阶段门通过」是条件句，不是结论。
- 闭卷排错 5 题（`STAGE3-GATE.md:69-75`）在文档与 Q&A 记录中都没有答案，属于未执行。
- 前提检查表把「接触夹持可复现」判为满足（`STAGE3-GATE.md:49`），依据是「3.4 复现 3 次」，与第四节的证据强度不符。
- 前提检查表把「导航稳定」判为满足（`STAGE3-GATE.md:50`），依据是「阶段 2 已完成」。但阶段 2 红队的 P0 项「AMCL 初始位姿 (0,0) 与 spawn 位姿错位」没有修复：`nav2.yaml:40-44` 仍是 `initial_pose` 全 0，地图 `maps/simple.yaml:4` 的 origin 是 `[-1.507, -3.020]`；同时世界文件在阶段 3 被改（桌子位置、桌高、障碍墙），地图未重建。这一项应判「不稳定」。

**P-5-5 DoD 与复盘未闭环**

- `tasks/3.1.md` 没有 DoD 章节，也没有三句话复盘；Q&A 记录里 3.1 段落同样没有复盘。按 `ANSWER-REVIEW.md:22` 第 9 条，缺复盘视为未完成，3.1 仍被标「已完成」。
- 3.2/3.3/3.4 的三句话复盘存在于 `.myfile/queryAndAnswerAfterTask.md`，但三个任务文件里的 DoD 四项全部未勾选（`tasks/3.2.md:85-88`、`3.3.md:84-88`、`3.4.md:86-90`）。任务文件内无法看出 DoD 已核对。
- 3.4 的输出项 2「物体物理核对结论」与输出项 4「effort 夹持力标定值」（`tasks/3.4.md:26-28`）在任务内没有结果，阶段门技术债表也承认这两项未落文档（`STAGE3-GATE.md:59/63`），但 3.4 已标「已完成」。

**P-5-6 阶段门文件路径与任务指定不一致**

- 任务指定 `doc/gates/GATE-3.md`，工作区实际是 `doc/stage/STAGE3-GATE.md`。阶段 2 的 `STAGE2-GATE.md`、`STAGE2-RED-TEAM.md` 也在 `doc/stage/` 下。文档路径没有统一约定，第三方按 `doc/gates/` 找不到阶段门设计。

### 判断

阶段 3 的核心能力（双臂接触夹持并抬起）有真实运行支撑，D23/D25/D26 三条范围变更也有 ADR。但阶段目标偏离明确存在：

- 「移动到目标位」缩水为原地上下 0.05 m，且这次缩水没有 ADR；
- 「托盘」在 PLAN 与 RISKS 中未同步修改；
- 「双臂 IK」只在 3.3 手工验证，未进入验收路径；
- 阶段门在自身规则下未完成（条件未勾选、闭卷无答案、盲区无结论）。

这些叠加起来，判定为「目标缩水 + 验收证据不足」。4 次运行日志真实存在，未发现伪造运行结果的证据；「已完成」状态与 DoD、验收项不符，构成「假通过」风险。能力方向成立，因此不判「不通过」。

### 建议

1. 二选一并落 ADR：要么补做水平搬移（定义目标位坐标、到位误差、过程记录），要么正式把「搬移」定义为 0.05 m 垂直抬升并同步 PLAN 与 TASKS。
2. 把 PLAN 阶段 3 的「托盘」改成交付对象的准确名称，或把 D25 的 ADR 反向同步进 PLAN 与 RISKS R8。
3. 补一次 `compute_ik` 的返回解记录（左右臂各一例），或在 PLAN 与 TASKS 中把阶段 3 的能力表述改为「关节位姿示教 + 轨迹规划」。
4. 把阶段门 5 项条件逐项执行并勾选，闭卷 5 题答案与 4 条盲区结论写入 `STAGE3-GATE.md`（本评审第一至五节已对 4 条盲区给出判断，可直接引用）。
5. 3.1 补 DoD 与复盘；3.2~3.4 勾选 DoD；3.4 补输出项 2、4 后重标状态。

---

## 六、重审条件

以下 P0 项闭环后可重审；任一项不做，结论保持「补充后重审」，其中第 1 项不补则改为「不通过」。

**P0-1 定义并验证「搬移」**

- 二选一：水平搬到定义好的目标位（记录起终点坐标、到位误差、物体相对夹爪位移），或补 ADR 把 0.05 m 垂直抬升定义为本阶段搬移并同步 PLAN/TASKS。
- 验收：文档中有目标位坐标与实测到位误差；运行记录中有对应数据。

**P0-2 掉落的量化判据与重复实验**

- 定义掉落阈值（物体相对夹爪位移或 z 下降量），全程记录 `cube` 位姿；跑 ≥10 次，记录成功/失败次数与每次结果。
- 验收：日志或数据文件中可直接读出「第 n 次：成功/失败 + 依据数值」。

**P0-3 物理参数修正与标定记录**

- 手指质量改真实量级并重算惯量；物体质量统一（0.01 或 0.02）；质心用实测或计算值；补 effort 标定表（含最小夹持力与余量）。
- 验收：URDF/SDF 与 D25/3.1/3.4 数值一致；标定表可复现。

**P0-4 场景拍板与同步**

- 明确最终桌高与桌子位置（0.4 m 还是 0.6 m）、物体最终形态；决定是否保留临时世界；世界还原与地图重建建任务。
- 验收：PLAN/RISKS/TASKS/DECISIONS 四处口径一致；阶段 4 前置条件写明。

**P0-5 阶段门补齐**

- 勾选 5 项通过条件；闭卷 5 题答案落盘；4 条盲区结论落盘；3.1 补 DoD 与复盘；3.2~3.4 勾选 DoD；3.4 输出项 2、4 补齐。
- 验收：`STAGE3-GATE.md` 无未勾选项、无未答题目。

**P0-6 接口文档修正**

- 3.3 的 group 名、chain 起点、group_state 名、IK 求解器；补 pick_ik 的 ADR；修 3.2 批复的 effort 符号；统一 `biadpt` 文件名。
- 验收：文档中的名字能在代码/SRDF/配置中原样搜到。

**P0-7 安全边界的最小闭环**

- 夹爪 effort 应用层限幅；合拢后用 `/joint_states` 判断接触替代 `sleep(500ms)`；FJT `wait()` 加超时；`plan()` 失败中止整条状态机；`run()` 前等待 action server。
- 验收：给出一次「拔掉控制器」或「规划失败」的注入实验，状态机在有限时间内中止并打印原因，不挂死、不继续下移。

**P1（可下阶段，但需记录归属）**

- MoveIt 规划场景加入桌子与物体，或明确「本阶段只允许静态位姿」的隔离理由。
- 固定 OMPL seed 或缓存规划结果。
- 单命令复现入口 + 目标位置参数化。
- RTF 基准（双臂运动 + 接触）量化，回填 R7。
- 双臂外伸后的 footprint（阶段 4 导航前）。

---

## 七、未提供证据的项

以下内容在工作区内没有可核对的原始材料，以上判断只基于已读到的文件与日志：

- 3.1、3.3 的运行日志与 IK 返回解（工作区日志只有 2026-12-04 的 3.4 运行）。
- 3.4 的运行截图或视频；「物体不掉」的目视结论没有对应的记录文件。
- effort 标定的原始数据（0.2 N 与 5.0 N 的来源、最小夹持力试值）。
- 阶段门闭卷 5 题的答案。
- 接触力、物体位姿、RTF 的时间序列数据。
- 阶段 3 期间对 `maps/simple.pgm` 的重新生成记录。

---

## 八、评审边界

- 未运行仿真，未修改任何文件（本文件除外）。
- 未采信 Q&A 记录中的转述作为物理证据；涉及运行结果的判断只引用 `.myfile/log/` 中的原始日志。
- 姿态与位移的手算结果均标注「推断」，未作为独立证据使用。
