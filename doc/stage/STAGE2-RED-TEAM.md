# 阶段 2 红队评审（独立复核）

评审时间：2026-12-01。评审方式：独立通读代码、文档与运行日志，不采信任何转述结论；模型姿态不靠手算 FK 推断，只记录模型文件里可直接读到的位姿与轴，以及日志里可直接观测的运行值。

证据来源：

- 代码：`biadapt_ws/src/biadapt_description/`（config、urdf、launch、maps）
- 文档：`doc/`（PLAN、TASKS、RISKS、DECISIONS、ANSWER-REVIEW、tasks/2.1~2.5、STAGE2-GATE）
- 日志：`.myfile/Archive/log/`（`20261127172718.log`、`20261130090203.log`、`20261201103714.log` 等）

---

## 总评

阶段 2 的导航闭环在代码层面能跑通，存在一次完整的成功运行日志（2026-11-30 09:02，`Goal succeeded`）。但验收证据链不完整：导航目标点未固化、AMCL 初始位姿与 spawn 位姿错位、到达误差未记录、2.3 建图仍是「补充后重审」而阶段门却已写「通过」。其中两条属于会直接破坏「自主导航可复现」的实质缺陷，两条属于治理结论与事实不符。结论为「补充后重审」。

---

## 一、模型与物理正确性

### 1.1 核验通过项（实证）

以下项经展开后的 URDF 直接核验，数值一致，无问题：

- 轮距一致：`BiAdaptRobot.xacro:11` `base_size_width=0.8` 等于 `biadapt_controller.yaml:24` `wheel_separation: 0.8`。
- 轮半径一致：`BiAdaptRobot.xacro:30` `wheel_radius=0.075` 等于 `biadapt_controller.yaml:25` `wheel_radius: 0.075`。
- 轮子中心离地正确：base_link 中心离地 0.135m（`above_ground = base_size_height/2 + wheel_radius = 0.06 + 0.075`），左轮 joint origin z 为 `-base_size_height/2 = -0.06`，轮心离地 0.075m，等于轮半径。
- 万向轮离地正确：`caster_wheel_radius=0.03`，caster joint origin z 使球心离地 0.03m。
- 激光离地正确：`BiAdaptRobot.xacro:65` laser_base joint origin 展开后离地 0.3m，与 `DECISIONS.md` D19 一致；2D 激光在 0.3m 高度，能扫到 0.4m 高桌子的侧面。
- 关节树完整：展开 URDF 显示 `base_footprint → base_link → torso_link → {laser_base_link, head_link, 左臂, 右臂}`，无断链；`base_joint` 为 fixed，`odom → base_footprint` 由 diff_drive_controller 发布，与 `D17` 设计一致。

### 1.2 问题

**P-1-1 双臂挂载朝向与全 0 初始位姿从未用 FK/IK 实证，实际姿态无任何可复现记录**

- 证据：`BiAdaptRobot.xacro:120` 左臂挂载 `rpy="0 PI/2 PI/2"`，`L128` 右臂 `rpy="0 PI/2 -PI/2"`；UR3 标准 `ur_macro.xacro` 在 `base_link` 与 UR base 之间还有一段 `base_fixed_joint` 绕 Z 转 π（其注释说明是 REP-103 对齐）。全 0 初始位姿由 `arm.xacro:25-31` `initial_positions` 全 0 给出。
- 结论：臂基座经两次 90° 级旋转挂载后，全 0 位姿下 tool0 在工作空间的哪个区域，代码与文档均无记录。`doc/RED-TEAM-STAGE2.md`（旧版）声称用 Gazebo/RViz 截图核验为「垂在身体两侧」，但本次评审未见该截图，且本评审不采信转述。此点只能由阶段 3 用 FK 实测确认，不能在评审中靠手算 FK 下结论。
- 影响：阶段 3 IK 可达性（RISKS.md 阶段 3 pre-mortem 第 1 条也承认「工作空间能否覆盖托盘从未验证」）。
- 建议：阶段 3 第一天用 FK 输出 tool0 在下垂初始态下能否反解到托盘，实测结论落文档；不靠推断。

**P-1-2 激光挂载父 link 与任务文档不符**

- 证据：`BiAdaptRobot.xacro:64` `laser_base` 的 `joint_parent="torso_link"`；`tasks/2.2.md:44` 写「fixed joint 挂到 base_link」。
- 影响：文档与实际模型不一致，但实际挂 torso_link 不影响功能（torso 为 fixed 挂 base_link，激光相对 base 位姿仍固定）。
- 建议：改文档，或确认后不处理（记录性质）。

**P-1-3 墙高文档 0.5m、实际 1.5m**

- 证据：`biadapt_world.xacro.sdf:79` `wall_size_height=1.5`，展开 world 后四面墙 `size` 均为 `… 1.5`；`tasks/2.2.md:58` 写「墙高 0.5m」。
- 影响：墙更高只让激光更容易扫到，不破坏 2D 建图；但文档与实现偏离。
- 建议：改文档。

---

## 二、接口与话题一致性

### 2.1 核验通过项

- cmd_vel 对齐已落地：`nav2.launch.py:67` 给 `controller_server` 加 remap `("cmd_vel", "/diff_drive_controller/cmd_vel")`，且 `nav2.yaml:86` `enable_stamped_cmd_vel: true`，两边消息类型均为 `TwistStamped`，对应 `DECISIONS.md` D21。
- slam_toolbox 坐标系参数正确：`slam_toolbox.yaml:4-7` `base_frame: base_footprint`、`odom_frame: odom`、`map_frame: map`、`scan_topic: /scan`，与激光 frame 和里程计一致。

### 2.2 问题

**P-2-1 AMCL 初始位姿 (0,0) 与机器人 spawn 位姿 (map 30,60) 错位**

- 证据：
  - `nav2.yaml:40-45` `set_initial_pose: true` 且 `initial_pose` x/y/yaw 全 0。
  - `gazebo.launch.py:34-39` spawn 只传 `name` 和 `topic`，无初始位姿，机器人落在 world (0,0)。
  - `maps/simple.yaml:4` `origin: [-1.507, -3.020, 0]`、`L3` `resolution: 0.050`，因此 world (0,0) 对应 map 像素 (30.14, 60.4)，与 initial_pose (0,0) 相差约 3 米。
  - 日志佐证：`20261130090203.log` 与 `20261127172718.log` 均出现 `[amcl]: Setting pose (0.000000): 0.000 0.000 0.000`，全程未见第二次人工重设 initial pose 的记录。
- 影响：AMCL 从错误位姿起算，map→odom 初始错位约 3m；导航「成功」要么依赖 AMCL 在运动中靠激光自纠正（不可复现），要么依赖日志未记录的人工干预。这直接破坏 2.4 验收项「无人工干预」。
- 建议：把 `initial_pose` 改为实际 spawn 位姿对应的 map 坐标（约 30.14, 60.4, 0），或在 launch 里把 spawn 位姿与 initial_pose 用同一变量统一；再验证一次「冷启动不改位姿直接导航」。

**P-2-2 controller_frequency 配置 10Hz，运行日志显示 20Hz**

- 证据：`nav2.yaml:76` `controller_frequency: 10.0`；`20261130090203.log` 打印 `[controller_server]: Controller frequency set to 20.0000Hz`。
- 影响：配置值与实际运行值不一致，说明该参数未按预期生效（可能被默认值 20 覆盖）。对纯 CPU 掉帧场景，频率高于预期反而加剧 H3 掉帧。
- 建议：确认参数是否被 RewrittenYaml 或 MPPI 内部参数覆盖；明确 controller 主循环实际频率，与 `model_dt` 约束一起核对。

**P-2-3 世界布局与任务文档坐标全部不符**

- 证据（展开 world 后实测坐标）：
  - 房间实际范围 x ∈ [-1.5, 4.5]、y ∈ [-3, 3]，房间中心 (1.5, 0)，墙在 `x=4.5/-1.5`、`y=±3`（`biadapt_world.xacro.sdf:102/112/122/132`）。
  - 桌子实际中心 `(4.35, 2.45)`，尺寸 0.2×1×0.4（`biadapt_world.xacro.sdf:150-151, 87-90`）。
  - `tasks/2.2.md:58-60` 写「墙在 ±3m 边界」「桌子中心 (3,0)」「桌边目标点建议 (2.4,0)」。
- 影响：文档记载的目标点 (2.4,0) 与实际桌子位置 (4.35,2.45) 完全对不上，任何按文档复现的人都会把目标点设错。这是「看似完成实则不稳定」的典型来源。
- 建议：重新计算并固化真实桌边目标点（桌子朝机器人一侧外侧 0.4m 约为 (3.85, 2.45)），写入文档与 launch 参数。

---

## 三、安全边界

**P-3-1 robot_radius 0.4 小于底盘矩形对角半径 0.5**

- 证据：`nav2.yaml:206`（local_costmap）与 `nav2.yaml:244`（global_costmap）均 `robot_radius: 0.4`；底盘 `0.6×0.8`（`BiAdaptRobot.xacro:10-11`），矩形对角 `sqrt(0.6²+0.8²)=1.0`，外接圆半径 0.5。
- 影响：costmap 用圆形投影，0.4 半径覆盖不到 0.5 对角，底盘四角会切入障碍而代价层判不出碰撞。2D 激光无法看到的低矮或高障碍尤其危险。
- 建议：改为 footprint 多边形（覆盖 0.6×0.8 矩形），或至少把 radius 提到 0.5；阶段 3 定双臂收拢位姿后连同臂轮廓一起重定。

**P-3-2 机械臂外伸完全不在 2D 轮廓内**

- 证据：costmap 只认 robot_radius 圆；双臂为 UR3（单臂工作半径约 0.5m），任何非下垂位姿都会远超 0.4/0.5 轮廓。
- 影响：阶段 2 导航时臂全 0 位姿下侥幸不撞；阶段 3 若「带臂导航」或「到达后臂外伸」，2D 代价层无法感知臂与障碍的碰撞。`STAGE2-GATE.md:22` 已把此项列为下阶段债，但未给出处理方案。
- 建议：阶段 3 开工前拍板「导航位姿 = 双臂收拢」，并据此定 footprint；若到达后需要臂外伸，则操作段改用 3D 碰撞或固定工作区隔离。

**P-3-3 核验通过项**

- `inflation_radius 0.7 > robot_radius 0.4`（`nav2.yaml:211/268` vs `L206/244`），膨胀层半径大于机器人半径，路径会留余量，大小关系正确。

---

## 四、可复现性

**P-4-1 导航目标点靠 RViz 手动点，无脚本固化**

- 证据：`tasks/2.4.md:71-72` 验收步骤为「RViz 加载地图，用 2D Pose Estimate 给初始位姿，用 2D Goal Pose 给目标点」。没有任何 launch 参数或脚本把目标点坐标固化。
- 影响：每次验收的目标点坐标由人手指点，无法复现「同一目标点、同一误差」；且与 P-2-3 的坐标矛盾叠加，复现者几乎必然点错位置。
- 建议：把目标点写进 launch 参数或独立脚本（`ros2 action send_goal`），去掉人工。

**P-4-2 导航成功不稳定，且「无人工干预」无法从日志证明**

- 证据：
  - `20261127172718.log`：`[bt_navigator]: Goal failed`，且 planner 连续打印 `worldToMap failed: mx,my: 120,… size_x,size_y: 120,124`（目标点在地图边界外）。
  - `20261130090203.log`：`[controller_server]: Reached the goal!`、`[bt_navigator]: Goal succeeded`，但 AMCL 初始位姿仍是错误的 (0,0,0)（见 P-2-1）。
- 影响：成功与失败并存；成功的这次初始位姿错误却能到达，说明路径上存在日志未覆盖的纠正机制（人工 RViz 纠偏或 AMCL 偶然收敛），无法判定「稳定可复现」。
- 建议：修复 P-2-1 后，按「冷启动 → 不改位姿 → 自动到桌边」连跑 N 次，记录每次到达误差。

**P-4-3 到达误差未记录**

- 证据：`tasks/2.4.md:37` 验收要求「到达误差 ≤ 0.2m（记录实测值）」；日志与文档中均无该数值；`2.4.md:92-96` 三句话复盘为空。
- 影响：阶段 2 核心验收的关键量化指标缺失。
- 建议：补测并记录实际到达误差。

**P-4-4 gazebo.launch.py 写死 /tmp 路径**

- 证据：`gazebo.launch.py:21-23` 把展开的 world SDF 写入 `/tmp/biadapt_world.sdf`。
- 影响：并发启动或 /tmp 被清理时，多实例互相覆盖同一文件，复现失败。
- 建议：改用临时文件或 mktemp，或直接由 xacro 内存传入。

**P-4-5 三句话复盘全部缺失**

- 证据：`tasks/2.3.md:98-102`、`tasks/2.4.md:92-96`、`tasks/2.5.md:81-85` 三处「三句话复盘」均为空模板。
- 影响：违反 `ANSWER-REVIEW.md:9`，且失去「为什么这样做」的机制记录，阶段门能力盘点（`ANSWER-REVIEW.md:42`）缺输入。

---

## 五、阶段目标偏离

**P-5-1 TASKS.md 与 STAGE2-GATE.md 结论自相矛盾**

- 证据：`TASKS.md:21` 明确写 2.3 slam_toolbox 2D 建图状态为「补充后重审」；`STAGE2-GATE.md:3` 写「状态：通过」，`L69` 写「阶段 2 结束门通过」。
- 影响：`ANSWER-REVIEW.md:48` 规定阶段门通过条件含「阶段内所有任务验收通过」。2.3 未通过却宣布阶段门通过，违反项目自身治理规则。
- 建议：先补 2.3 验收闭环，把状态改成「已完成」，或如实把阶段门结论改为「未通过」。

**P-5-2 STAGE2-GATE 前提检查表格 5 项全「待填」，结论却写「1-4 稳定满足」**

- 证据：`STAGE2-GATE.md:31-37` 前提检查表 5 项状态全部是「待填」；`L73` 却写「前提检查：1-4 稳定满足，5 不稳定」；`L59-62` 阶段回顾（继续/停止/开始）为空，`L65` 不懂清单为空。
- 影响：阶段门最关键的「前提检查」步骤没有实际执行，结论与表格事实不符。这是阶段门结论无效的直接证据。
- 建议：逐项真实填写前提检查（尤其「底盘导航到桌边可复现」「到达后不漂移」），再据此定阶段门结论。

**P-5-3 2.5 rtabmap 标「已完成」，但点云配准大面积失败，R9 结论未落盘**

- 证据：
  - `20261201103714.log`：`rgbd_odometry` 大量 `Registration failed: Not enough inliers`（500+ 次）、`All projected points are outside the camera`、`Could not get odometry pose from TF … extrapolation into the future`（505 次）。
  - `RISKS.md:13` R9 状态仍为「关注中」；`tasks/2.5.md:37` 验收项 3 要求「结论明确：纯 CPU 下 RGB-D 点云 SLAM 可行/不可行，写入 R9 状态」，该结论未写入。
- 影响：2.5 的「完成」与验收项 3（R9 结论）未闭环；点云质量差的事实与 STAGE2-GATE 技术债 #4 一致，但任务状态未反映这一未闭环。
- 建议：补 R9 结论（可行/不可行 + 依据），并明确 2.5 的验收边界是「离线跑通」而非「高质量点云」。

**P-5-4 2.4 文档写 RegulatedPurePursuit，实现用 MPPI，无 ADR**

- 证据：`tasks/2.4.md:51` 写「controller_server 用 RegulatedPurePursuit」；`nav2.yaml:105` 实际 `plugin: nav2_mppi_controller::MPPIController`；`DECISIONS.md` 无 MPPI 相关 ADR。
- 影响：实现偏离文档且无决策记录，后续（阶段 3 掉帧排查）无法回溯为何选 MPPI。
- 建议：补一条 ADR 记录「MPPI 替代 RegulatedPurePursuit」的背景与代价，或改回文档方案。

**P-5-5 范围蔓延评估：无明显蔓延**

- 阶段 2 的 5 个子任务均落在 PLAN.md 阶段 2 范围内；rtabmap 是 PLAN 明确要求的「概念简单跑通」；离线 bag 回放是 RISKS.md R9 既定的降级方案。未发现某任务花了远超其价值的精力。结论：范围控制合格，问题集中在「验收闭环」与「结论一致性」，而非范围。

---

## 三档结论

**补充后重审。**

依据：

- 导航闭环能力已建立，有成功运行日志（`20261130090203.log` 的 `Goal succeeded`），非「完全没跑通」。
- 但存在两条实质缺陷，破坏「自主导航可复现」这一阶段 2 核心验收：AMCL 初始位姿与 spawn 位姿错位（P-2-1）、导航目标点未固化且文档坐标与实际世界布局矛盾（P-2-3/P-4-1/P-4-2）。
- 另有一条安全边界缺陷（robot_radius 覆盖不足，P-3-1）与两条治理缺陷（2.3 未通过却标阶段门通过、前提检查表格未填却写结论，P-5-1/P-5-2）。
- 上述均可通过明确的补充/修复项闭环，补完后可重审，不存在方向性不可行问题。

---

## 阶段 3 开工前提清单（按优先级）

### P0 阻塞项（开工前必须修复或拍板）

1. **修复 AMCL 初始位姿错位（P-2-1）**：`nav2.yaml` 的 `initial_pose` 改为实际 spawn 位姿对应的 map 坐标，或让 spawn 位姿与 initial_pose 同源；冷启动不改位姿直跑一次验证。
2. **纠正 STAGE2-GATE 结论（P-5-1/P-5-2）**：真实填写前提检查表 5 项；2.3 先闭环（补地图对齐、TF 链验收证据）再把状态从「补充后重审」改为「已完成」，否则阶段门结论撤销重写。
3. **钉死静态几何（P-2-3）**：锁定「桌边目标点 + 托盘摆放位姿 + 到达后 tool0 与托盘的相对几何」，把正确坐标写进文档与 launch 参数；删除文档里的错误坐标 (2.4,0)/(3,0)。
4. **修复 robot_radius/footprint（P-3-1）**：改为覆盖 0.6×0.8 矩形的 footprint 多边形或半径 0.5；连同「导航位姿=双臂收拢」一起拍板。

### P1 重要项（阶段 3 第一天必须做）

5. **FK/IK 实测臂可达性（P-1-1）**：用 FK 输出全 0 初始态下 tool0 能否反解到托盘位置，实测结论落文档，不靠手算或截图转述；不可达先调停靠位姿或托盘位置，不改臂安装。
6. **导航目标点脚本化（P-4-1）**：用 launch 参数或脚本发 goal，去掉 RViz 手动点；记录到达误差（P-4-3）。
7. **量到达误差并验证 ≤0.2m**：若阶段 3 抓取要求更严，直接按抓取预算收紧到 0.05/0.05（与 H4 定位容差一起定）。
8. **相机视野拍板（H2）**：RGB-D 无俯仰、朝前平视，看不到 0.4m 高桌面上的托盘；阶段 3 前二选一「加俯仰/近距相机」或「明确放弃视觉、固定坐标抓取」。

### P2 常规项（阶段 3 中后期）

9. **掉帧基准（H3）**：叠加双臂 JTC 与接触前，先做「双臂运动 + 接触」RTF 基准；核对 MPPI `period ≤ model_dt` 约束与实际 controller 频率（P-2-2）。
10. **补 rtabmap 的 R9 结论（P-5-3）**：明确纯 CPU 下 RGB-D 点云 SLAM 可行/不可行，更新 RISKS.md R9 状态。
11. **补 MPPI 的 ADR（P-5-4）**：在 DECISIONS.md 记录 MPPI 替代 RegulatedPurePursuit 的决策与代价。
12. **清小债**：gazebo.launch.py 的 /tmp 写死（P-4-4）、laser 父 link 与墙高的文档纠正（P-1-2/P-1-3）、三句话复盘补填（P-4-5）。
