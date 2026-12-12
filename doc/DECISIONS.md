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

- 背景：阶段 3 原计划用托盘（低重心、宽底座、高摩擦底面）。实际物体设计为组合物体：底座 0.1³ + 突出边缘 0.3×0.3×0.02（双臂夹）+ 中间把手 0.04²×0.08（单臂夹）+ 顶部 0.08²×0.02，质心约 0.0966m（几何计算值），质量 0.01kg（以模型为准）。
- 备选项：沿用托盘；用带边缘+把手组合物体。
- 决定：用组合物体。双臂夹边缘（0.3×0.3，夹取点离重心近、力矩小），单臂夹把手（阶段 5）。3.4（建模型）与 3.5（空载夹持搬移）合并为 3.4「双臂空载夹持搬移（阶段 3 验收）」。
- 后果：阶段 3 验收对象从「托盘」变「组合物体」；单臂夹把手的稳定性（R8）留阶段 5 前验证；TASKS.md 3.4/3.5 合并、3.5 删除。

### D26 3.4 实现方案从 MTC 改为 MoveGroup 状态机

- 背景：3.4 原计划用 MTC（moveit_task_constructor）的 Merger 实现双臂同步夹持搬移。实际踩坑：MTC 的 stage 在 plan 阶段执行（effort 副作用时机错乱）、MTC 对非轨迹动作（effort 夹爪）无原生支持、MoveIt2 的 MoveGroupInterface 双臂 `move()` 受 move_group 单轨迹锁限制（`Cannot push a new trajectory while another is being executed`）。
- 备选项：MTC（Merger + execute_task_solution）；MoveGroup 状态机 + 直接发 FollowJointTrajectory。
- 决定：MoveGroup 状态机（`biadapt_move_group` 包）。夹爪 effort 用外部 publisher；双臂同步用「MoveGroupInterface::plan 分别规划 + 两个 FollowJointTrajectory action client 同时发」绕过 move_group 单轨迹锁。
- 后果：放弃 MTC（`biadapt_mtc` 包废弃）；3.4 落地为 `biadapt_move_group` 包；双臂同步控制精确；阶段 4 技能原语用状态机动作封装。

### D27 阶段 3 的「搬移」定义为垂直抬升 0.05m，不做水平搬移

- 背景：PLAN 阶段 3 验收原写「双臂抬起托盘移动到目标位」。红队评审（`doc/stage/STAGE3-RED-TEAM.md` P0-1）指出实际实现只有原地上下 0.05m，无水平位移，与「移动到目标位」不符。
- 备选项：补水平搬移（定义目标位 + 到位误差 + 过程记录）；把「搬移」定义为垂直抬升 0.05m 并同步 PLAN。
- 决定：不做水平搬移。阶段 3 的搬移 = 双臂夹持后垂直抬升 0.05m，验证「接触夹持能托起物体」。水平搬运留阶段 4（技能原语 + 导航联动）。
- 后果：PLAN 阶段 3 验收同步改为「垂直抬升 0.05m 不掉」；3.4 验收同步；阶段 4 才做水平搬运。

### D28 IK 求解器从 ur_kinematics 改为 pick_ik

- 背景：3.3 原计划用 UR 官方 `ur_kinematics/UR3KinematicsPlugin`（解析解）。本机 ROS2 Jazzy 无 `ur_kinematics` 的 apt 包，`ur_kinematics` 插件加载失败（`InitStageException` / kinematics plugin not found）。
- 备选项：源码编译 ur_kinematics；改用 pick_ik（PickNik 官方 IK，apt 可装）；改用 KDL（MoveIt 自带数值解）。
- 决定：用 `pick_ik/PickIkPlugin`。KDL 作为备选。
- 后果：3.3 文档与 `kinematics.yaml` 同步改为 pick_ik；IK 求解为优化法（非解析解），成功率和速度满足当前场景。

### D29 局部控制器采用 MPPI（与 2.4 文档的 RegulatedPurePursuit 不一致）

- 背景：2.4 落地 nav2 时，`nav2.yaml` 的 `FollowPath` 采用 `nav2_mppi_controller::MPPIController`（沿袭 nav2 参数模板），而 `doc/tasks/2.4.md` 写的是 RegulatedPurePursuit，实现与文档不一致且此前无记录。
- 备选项：RegulatedPurePursuit（轻量、纯 CPU 友好、参数少）；MPPI（采样优化，避障与动态响应好，计算重）。
- 决定：保留 MPPI，2.4 文档以 `nav2.yaml` 实现为准。
- 后果：MPPI 避障与动态响应更好；代价是纯 CPU 下单次计算重，实测控制循环约 5.8Hz（期望 10Hz），并受 `controller period ≤ model_dt` 约束。若阶段 4/5 掉帧成为瓶颈，再评估换回 RegulatedPurePursuit。

## 阶段 4 决策

### D30 阶段 4 搬移语义从「搬到 B 台」改为「举高再放下」

- 背景：PLAN 阶段 4 验收原写「自然语言『把托盘搬到 B 台』自动规划执行成功」；D27 曾承诺「水平搬运留阶段 4」。但阶段 4 学习目标是软件架构（技能原语 + 规划器/执行器分离），跨台水平搬运的接触夹持物理难度大且非该学习目标。
- 备选项：保留「搬到 B 台」（跨台水平搬运）；改为「举高再放下」（双臂夹取 → 举高 → 放下）。
- 决定：阶段 4 搬移演示 = 双臂夹取 → 举高 → 放下；PLAN 阶段 4 验收同步改为「自然语言指令 → LLM 规划 → 技能调用自动执行成功」。
- 后果：水平搬运移出项目验收路径，D27 的「水平搬运留阶段 4」承诺随之作废；阶段 5「完成任务」= 单手夹把手 + 举高放下，不含水平搬移；阶段 4 聚焦软件架构。范围变更提前记 ADR 并同步 PLAN，避免重演阶段 3 红队 P-5-1 指出的「目标缩水无记录」问题。

### D31 阶段 4 场景扩展：多物体 + 序列结构变化，放弃多目标位 + move_to

- 背景：D30 后「举高放下」场景的规划决策空间为零（技能序列结构唯一，LLM 只做槽位填充，不检验「规划」能力）。评估「多目标位 + move_to」时发现双臂夹持时 tool0 离臂基座约 0.45m、UR3 reach 上限 0.5m，水平移动余量约 0.05m，物理上不可行或价值极低。
- 备选项：多目标位 + move_to（受 reach 余量硬约束）；多物体 + 动作类型（wait 等让序列结构变化）；空载导航进序列。
- 决定：关键路径 = 多物体（组合物体 + 方块）+ 不同动作类型（wait）+ 技能移除重规划离线预演；可选进阶 = 空载导航进序列（navigate_to 封装 nav2）；放弃多目标位 + move_to。
- 后果：阶段 4 验收扩展为「多物体选择 + 序列结构变化」，真正检验规划器的序列组织能力；技能移除预演验证注册表可动态移除；导航技术债（footprint、世界还原、地图重建、AMCL、停靠容差）作为 4.5 可选进阶清账。

### D32 技能前置条件用「可检查布尔条件」建模，不建 PDDL

- 背景：技能前置条件建模方式选择。PDDL 属于 TAMP/长时程/安全关键场景，本项目「简单几步 + LLM 工具调用」用不上；但「一句自然语言描述」无法被执行器机器检查，阶段 5 重规划缺语义依据。
- 备选项：PDDL/符号规划；自然语言描述；可检查布尔条件。
- 决定：不建 PDDL；每个技能前置条件用「可检查布尔条件」（如「左臂 controller active」「物体在可及位」），执行器调用前检查，不满足则反馈规划器重规划。
- 后果：阶段 5 的「左臂关节卡死」检测结果天然是「dual_arm_pick 前置条件不满足」的实例，触发重规划的机制根因成立；避免 PDDL 的建模成本与脆弱性。

### D33 最终场景定义：桌高 0.6m，桌子位于四面墙围合区左上角

- 背景：PLAN 阶段 3 边界原写桌高 0.4m；3.1 实测 0.4m 不可达（垂直差 0.365m，水平可达半径约 0.34m），阶段 3 改用 0.6m 桌高跑通。world 文件当前为桌高 0.6、桌位 (0.4, 0)、障碍墙被注释；文档、代码、地图三方不一致，且桌高变更没有 ADR。
- 备选项：保留 0.4m 并重做可达性、重验证夹持；采用 0.6m（阶段 3 已验证可达）。
- 决定：最终场景 = 桌高 0.6m；桌子位于四面墙围合区左上角（贴 x=4.5、y=3 两面墙，具体坐标以 world 文件为准）；障碍墙保留；物体为组合物体（D25）。阶段 4 关键路径按固定 spawn 就位，导航相关（地图重建、AMCL initial_pose 与 spawn 同源、停靠容差）归 4.5 可选进阶清账。
- 后果：阶段 4 关键路径用 0.6m 桌高；PLAN/2.2/3.1/launch 坐标同步；地图重建与 AMCL 修复归 4.5；R8 单手夹把手的几何基于 0.6m 桌高。

### D34 LLM 接入要求：结构化输出 + 可替换前端，供应商在 4.3 拍板

- 背景：阶段 4 核心依赖云端 LLM 高层规划，但全仓无供应商、模型、API、结构化输出方式的决策记录；阶段 4 的可复现性依赖 LLM 版本与提示词。
- 备选项：OpenAI function calling + structured outputs；Anthropic tool use；DeepSeek function calling；其他云端；本地模型（纯 CPU 不可行）。
- 决定：LLM 接入要求——支持 function calling / tool use 的结构化输出（JSON schema strict）；temperature 低（0~0.1）；few-shot 示例；schema 校验失败时带原始指令重试；规划器接口不绑定供应商（阶段 6 换 DSH）。最终供应商与模型版本在 4.3 拍板。
- 后果：4.3 前需确认供应商与 API key；规划器 LLM 前端可替换；供应商选择影响结构化输出的实现细节。

### D35 阶段 5 故障注入时机钉死为「夹取前」

- 背景：PLAN 阶段 5 只说「注入左臂关节卡死」，未定义注入时机。故障发生在夹取前、夹取中、抬升中、放下后，物理难度差异很大：夹取中/抬升中需要「中断 + 恢复 + 物体状态」三环，当前设计未覆盖；夹取前物体在桌面原位、双臂未接触，中断恢复最简单。
- 备选项：夹取前注入（场景 A）；夹取中注入；抬升中注入；不限定时机。
- 决定：阶段 5 的故障注入时机钉死为「夹取前」——故障发生时双臂尚未接触物体，物体在桌面原位。
- 后果：阶段 5 仅验证「检测 → 重规划 → 单臂完成任务」，不验证「双臂夹持中途接管」；中断恢复简化为「右臂退回接近位，物体不动」；`single_arm_pick` 前置「把手可及」在物体未移动时成立；夹取中/抬升中场景列为后续扩展，不压阶段 5 验收。

### D36 阶段 4 场景简化：单物体 + setNamedTarget 进关键路径

- 背景：D30 后阶段 4 场景「举高放下」的规划决策空间为零；D31 曾决定「多物体 + 序列结构变化」进关键路径。但「多物体」主要验证「物体参数选择」（槽位填充），不是「序列规划」；且多物体增加「夹取点参数化 + 可达性验证」工作。`setPoseTarget` 依赖 IK（pick_ik 优化法），偶发失败，增加不稳定性。
- 备选项：保留多物体 + setPoseTarget 进关键路径；单物体 + setNamedTarget 进关键路径，多物体 + setPoseTarget 作为可选进阶。
- 决定：阶段 4 关键路径 = 单物体 + `setNamedTarget`（固定位姿示教）；多物体 + `setPoseTarget`（坐标 + IK）作为可选进阶，不压关键路径。
- 后果：阶段 4 验收聚焦「序列结构变化（wait）+ 规划器/执行器分离」，不依赖 IK 成功率；多物体、setPoseTarget 留作扩展；4.1 步骤 3 参数化从「坐标 + compute_ik」调整为「命名位姿优先，坐标 + IK 可选」；「规划」的真实决策空间由 wait 等序列结构变化提供。

### D37 阶段 4 不做 CollisionObject 与固定 OMPL seed

- 背景：4.1 原计划把桌子/物体作为 CollisionObject 加入 planning scene（防撞桌），并固定 OMPL seed 保证轨迹可复现。但物体是「被操作对象」，整个包围盒会阻碍夹取（夹爪要进入包围盒）；MoveIt2 也没有通过 YAML 配置 OMPL seed 的入口（OMPL RNG 全局管理）。
- 备选项：CollisionObject + seed；不做 CollisionObject（固定位姿示教 + 允许接触），不固定 seed（plan 缓存 + execute）。
- 决定：不做 CollisionObject；不固定 OMPL seed。技能执行用 `setNamedTarget` 固定位姿示教（夹取时允许接触），轨迹可复现靠「plan 一次、缓存、重复 execute」。
- 后果：阶段 4 技能执行不依赖场景碰撞体（夹取时允许接触，规避包围盒阻碍）；可复现靠 plan 缓存，不依赖 seed；阶段 7 评测前若需要轨迹一致，用 plan 缓存或多次统计。CollisionObject 留作「静态障碍防撞」的后续扩展。

### D38 LLM 供应商定 DeepSeek，规划器接口与供应商解耦

- 背景：D34 要求 4.3 拍板 LLM 供应商。阶段 4 的可复现性依赖模型版本与结构化输出方式；但规划器、执行器、注册表的接口不应随供应商变化。阶段 6 要把规划器前端换成 DSH，供应商解耦是前提。
- 备选项：OpenAI structured outputs；Anthropic tool use；DeepSeek function calling / JSON 模式；本地模型。
- 决定：供应商用 DeepSeek（`deepseek-chat`，OpenAI 兼容 API，支持 JSON 模式 / function calling）；规划器只依赖 `LLMClient` 抽象，`DeepSeekClient` 是实现之一，`make_llm_client()` 工厂按 `provider` 创建；`provider`、`model`、`base_url` 由配置注入，`api_key` 从环境变量 `DEEPSEEK_API_KEY` 读取，不进仓库。
- 后果：DeepSeek API 变更只影响 `DeepSeekClient`；阶段 6 换 DSH 时新增 `DSHClient(LLMClient)` 或替换工厂，规划器/执行器/注册表不动；换供应商只改配置与工厂，不改规划器逻辑。
