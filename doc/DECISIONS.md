# 设计决策日志（ADR）

本文件记录项目关键技术决策。每条决策按 ADR 四要素写：**背景**（为什么需要决定）、**备选项**（有哪些候选）、**决定**（选了什么）、**后果**（影响与代价）。纯参数类决策只写「决定 + 理由」，不硬凑备选项与后果。

历史决策已从 `.myfile/DESIGN_DECISIONS.md` 迁移至此，原文件作废。

## 模型与仿真

### D1 单源 xacro

- 背景：URDF 与 SDF 双份模型会漂移不同步。
- 备选项：手写 URDF + 手写 SDF；单源 xacro + 工具生成 SDF。
- 决定：URDF/xacro 是唯一模型源，SDF 由 `ros_gz_sim create` 从 `/robot_description` 生成，不手写 SDF。
- 后果：模型只维护一份；SDF 特有字段（传感器、材质、插件）需在 URDF 里用 `<gazebo>` 标签嵌入，受 sdformat 转换能力限制。

### D2 world 名 biadapt

- 决定：仿真 world 名 `biadapt`。理由：gz-sim 8 的仿真时钟发布在 world 级话题 `/world/<world名>/clock`，不用默认 `empty`，避免命名空间冲突。

### D3 传感器嵌在 URDF 里

- 背景：延续单源原则。
- 决定：gpu_lidar、rgbd_camera 写在 `urdf/sensor.xacro`，带 `<gz_frame_id>` 指定 frame。
- 后果：sensor 数据 frame 对齐 TF 树；但传感器需 world 加载 `gz-sim-sensors-system` 才有数据。

## 控制架构

### D4 整机统一 ros2_control

- 背景：nav2、MoveIt2 都基于 ros2_control。
- 决定：一个 controller_manager 管底盘 + 双臂 + 夹爪 + joint_state_broadcaster。
- 后果：阶段 5 单臂失效时，停掉对应 controller 即控制层原子卸载。

### D5 左右臂分两个 controller

- 决定：`left_arm_controller` / `right_arm_controller` 分开，不合并。
- 后果：阶段 5 单臂失效时原子卸载对应 controller；代价是双臂协同需上层协调两个 controller。

### D6 关节接口

- 决定：双臂用 position，轮子用 velocity，夹爪用 position。
- 理由：双臂要精确到位用 position；轮子差速驱动用 velocity；夹持力由 `parallel_gripper_controller` 的 effort 控制。

### D7 底盘用 diff_drive_controller

- 背景：gz 内置 DiffDrive 插件只在仿真可用。
- 决定：用 `diff_drive_controller`（ros2_controllers），不用 gz 内置 DiffDrive。
- 后果：odom/tf 由 ROS 原生发布，仿真实物通用；但 cmd_vel 话题名是源码硬编码的 `~/cmd_vel`，与 nav2 的 `/cmd_vel` 需 remap 对齐（见 D21）。

## 机械臂与夹爪

### D8 双臂对称安装（非镜像）

- 决定：左臂 rpy `(0, π/2, π/2)`，右臂 `(0, π/2, -π/2)`。
- 理由：UR 臂无左右版本，镜像无功能收益。

### D9 夹爪 spike 阶段单活动手指

- 决定：阶段 1 夹爪用 finger_l prismatic + finger_r fixed。
- 理由：spike 只验证接触可行性，单活动手指避开 mimic 在 URDF→SDF 转换里的坑。
- 后果：阶段 3 换对称两指。

### D10 接触非吸附

- 背景：阶段 5 故障自适应需要真实接触。
- 决定：抓取靠摩擦/几何约束，不用 attach/weld。
- 后果：吸附会掩盖接触失效；接触夹持物理不稳定是 R1 风险，1.7 已用 spike 验证可行。

## 已定死的参数

### D11 wheel_separation = 0.8

- 决定：`wheel_separation = 0.8`，等于 `base_size_width`。
- 理由：写错会导致 odom 转弯角速度/里程计漂移。

### D12 双臂关节顺序

- 决定：`shoulder_pan, shoulder_lift, elbow, wrist_1, wrist_2, wrist_3`。

### D13 torso 与 head 尺寸

- 决定：torso 高 0.8m，head 0.2×0.2×0.1m。

### D14 命名前缀

- 决定：左 `left_`、右 `right_`（轮子 `left_wheel_joint`、双臂 `left_shoulder_pan_joint`、夹爪 `left_gripper_finger_l_joint`）。

### D15 夹爪/方块物理

- 决定：手指摩擦 mu1=mu2=1.0；方块 0.05m、0.01kg，放在臂基座 0.5m 工作半径内。

## 调试约定

### D16 debug.xacro 带开关

- 决定：`debug.xacro` 用 `debug_enable`（默认 false）开关，gz 的 JointPositionController 直接控制关节做调试，正式 ros2_control 链路不加载。

## 阶段 2 决策

### D17 base_frame_id = base_footprint

- 背景：diff_drive_controller 默认 `base_frame_id = base_link`，但本项目 URDF 根是 `base_footprint`，robot_state_publisher 发 `base_footprint → base_link`。
- 决定：`base_frame_id: base_footprint`。
- 后果：形成 `odom → base_footprint → base_link` 完整链，避免 base_link 双父节点冲突。

### D18 caster 摩擦 = 0

- 背景：2.1 验证发现原地转时 odom 转了但 Gazebo 真值不转。
- 根因：caster 是 `continuous` 绕 y 的单自由度伪万向轮，接触摩擦默认约 1.0，原地转时球被地面拖住、轮子空转。
- 决定：caster 的 gazebo 接触摩擦改为 0。
- 后果：原地转恢复；odom 转角仍有约 7° 侧滑误差（轮式 odom 固有），2.3 建图靠激光匹配纠正。

### D19 激光下移到 laser_base_link

- 背景：gpu_lidar 原挂 head（约 1.1m 高），扫不到 0.4m 桌子，2D 地图上桌子不可见。
- 决定：新增 `laser_base_link`（fixed 挂 torso_link 前部），gpu_lidar 下移到离地 0.3m，`gz_frame_id="laser_base_link"`；head 只留 RGB-D。
- 后果：2D 激光能扫到桌子和墙；head 的 RGB-D 留给 2.5 rtabmap；激光正后方视野被 torso 遮挡（可接受的退化）。

### D20 材质用纯色分量

- 背景：SDF 里 `<material>Gazebo/Grey</material>` 文本简写不合法（sdformat 忽略，材质变空→黑）；`<script><name>` 又缺 uri 报错。
- 决定：材质用纯色分量（ambient/diffuse），`config/base.xacro` 定义 `PALETTE` 调色板 + 四个材质宏 `mat_color/mat_metal/mat_glass/mat_emissive`。
- 后果：绕开 SDF 脚本材质 uri 的坑，颜色语义化、可维护；代价是拿不到内置纹理（墙纹理等需自配颜色）。

### D21 cmd_vel 对齐（2.4 落地）

- 背景：diff_drive_controller 订阅硬编码 `~/cmd_vel`（=/diff_drive_controller/cmd_vel，TwistStamped）；nav2 controller_server 发布 `/cmd_vel`（TwistStamped，`enable_stamped_cmd_vel` 默认 true）。
- 决定：两边类型已一致，只需 remap 话题名；2.4 接入 nav2 时给 `controller_server` 节点加 `("cmd_vel", "/diff_drive_controller/cmd_vel")`。
- 后果：2.1 已确认现状，2.4 落地 remap。

### D22 slam_toolbox 建图参数

- 背景：2.3 建图，slam_toolbox 的地图更新触发阈值决定更新频率与计算量，影响地图平滑度。
- 决定：`minimum_travel_distance: 0.1`（移动 0.1m 触发一次地图更新）、`minimum_travel_heading: 0.1`（转 0.1rad 触发一次）。
- 后果：小步移动也能及时更新地图，地图更平滑；代价是更新更频繁、计算量略增。

### D23 阶段 3 验收去掉「带载」，改为空载托盘夹持 + 搬移

- 背景：PLAN 阶段 3 验收原文为「双臂抬起带载托盘…载物不掉」。评审「带载是否为本项目关键因素」确认：项目核心是故障检测 + 高层重规划（阶段 5），载物不参与残差检测（检关节数据）与重规划（切技能）的任何机制，只增加接触夹持的力/力矩难度。
- 备选项：保留带载（原计划）；去掉带载，只做空载托盘夹持 + 搬移。
- 决定：去掉带载。阶段 3 验收改为「双臂抬起托盘移动到目标位，托盘不掉，接触夹持可复现」。
- 后果：阶段 3 任务链由「空载夹持 → 带载抬起 → 带载搬移」简化为「空载夹持 → 空载搬移」；阶段 5 单手边缘抓取力矩减小，R8 风险下降。PLAN.md 阶段 3 目标与验收文字、RISKS.md 约束 4 同步修改。

### D24 夹爪控制从 position 改 effort 力控

- 背景：gz_ros2_control 1.2.20（Gazebo Harmonic）的 position 接口对 prismatic joint 不可靠：竖直姿态下手指受重力垂落到 limit（issue #192），goal 接近 limit 时失控跑到对侧 limit（issue #165），实测出现偶发 ABORT。position 控制律为 `velocity = position_proportional_gain × error × update_rate`，本质是速度逼近，在重力与 limit 边界无法稳定保持位置。
- 备选项：position 接口（调大 velocity limit / 调 position_proportional_gain 缓解）；effort 力控（forward_command_controller）。
- 决定：改用 effort 力控。4 个 finger joint 独立 prismatic（无 mimic），各配 `forward_command_controller/ForwardCommandController`（`interface_name: effort`），开合由 topic 发 effort 驱动。
- 后果：夹爪从 action 接口改为 topic 接口（`Float64MultiArray`）；effort 开环无精确位置控制，只能「张到 limit」或「合到接触力平衡」；重力由 effort 顶住（实测 5.0 / -5.0 可顶回）。TASKS.md 3.2 与 `doc/tasks/3.2.md` 同步修改。

### D25 物体从「托盘」改为「带边缘+把手组合物体」，3.4/3.5 合并

- 背景：阶段 3 原计划用托盘（低重心、宽底座、高摩擦底面）。实际物体设计为组合物体：底座 0.1³ + 突出边缘 0.3×0.3×0.02（双臂夹）+ 中间把手 0.04²×0.08（单臂夹）+ 顶部 0.08²×0.02，质心 (0, 0, 0.0575)，质量 0.02kg。
- 备选项：沿用托盘；用带边缘+把手组合物体。
- 决定：用组合物体。双臂夹边缘（0.3×0.3，夹取点离重心近、力矩小），单臂夹把手（阶段 5）。3.4（建模型）与 3.5（空载夹持搬移）合并为 3.4「双臂空载夹持搬移（阶段 3 验收）」。
- 后果：阶段 3 验收对象从「托盘」变「组合物体」；单臂夹把手的稳定性（R8）留阶段 5 前验证；TASKS.md 3.4/3.5 合并、3.5 删除。

### D26 3.4 实现方案从 MTC 改为 MoveGroup 状态机

- 背景：3.4 原计划用 MTC（moveit_task_constructor）的 Merger 实现双臂同步夹持搬移。实际踩坑：MTC 的 stage 在 plan 阶段执行（effort 副作用时机错乱）、MTC 对非轨迹动作（effort 夹爪）无原生支持、MoveIt2 的 MoveGroupInterface 双臂 `move()` 受 move_group 单轨迹锁限制（`Cannot push a new trajectory while another is being executed`）。
- 备选项：MTC（Merger + execute_task_solution）；MoveGroup 状态机 + 直接发 FollowJointTrajectory。
- 决定：MoveGroup 状态机（`biadapt_move_group` 包）。夹爪 effort 用外部 publisher；双臂同步用「MoveGroupInterface::plan 分别规划 + 两个 FollowJointTrajectory action client 同时发」绕过 move_group 单轨迹锁。
- 后果：放弃 MTC（`biadapt_mtc` 包废弃）；3.4 落地为 `biadapt_move_group` 包；双臂同步控制精确；阶段 4 技能原语用状态机动作封装。

### D27 阶段 3 的「搬移」定义为垂直抬升 0.05m，不做水平搬移

- 背景：PLAN 阶段 3 验收原写「双臂抬起托盘移动到目标位」。红队评审（`doc/RED-TEAM-STAGE3.md` P0-1）指出实际实现只有原地上下 0.05m，无水平位移，与「移动到目标位」不符。
- 备选项：补水平搬移（定义目标位 + 到位误差 + 过程记录）；把「搬移」定义为垂直抬升 0.05m 并同步 PLAN。
- 决定：不做水平搬移。阶段 3 的搬移 = 双臂夹持后垂直抬升 0.05m，验证「接触夹持能托起物体」。水平搬运留阶段 4（技能原语 + 导航联动）。
- 后果：PLAN 阶段 3 验收同步改为「垂直抬升 0.05m 不掉」；3.4 验收同步；阶段 4 才做水平搬运。

### D28 IK 求解器从 ur_kinematics 改为 pick_ik

- 背景：3.3 原计划用 UR 官方 `ur_kinematics/UR3KinematicsPlugin`（解析解）。本机 ROS2 Jazzy 无 `ur_kinematics` 的 apt 包，`ur_kinematics` 插件加载失败（`InitStageException` / kinematics plugin not found）。
- 备选项：源码编译 ur_kinematics；改用 pick_ik（PickNik 官方 IK，apt 可装）；改用 KDL（MoveIt 自带数值解）。
- 决定：用 `pick_ik/PickIkPlugin`。KDL 作为备选。
- 后果：3.3 文档与 `kinematics.yaml` 同步改为 pick_ik；IK 求解为优化法（非解析解），成功率和速度满足当前场景。
