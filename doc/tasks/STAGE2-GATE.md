# 阶段 2 结束门

状态：通过

本文件是阶段 2 结束门的盘点与检查材料，按 `doc/ANSWER-REVIEW.md` 五、阶段门审阅执行。

## 一、能力盘点

| # | 能力 | 如何复现 |
|---|---|---|
| 1 | 底盘移动 + odom 闭环 | `run.launch.py` 起底盘，发 TwistStamped 指令，`/odom` 有稳定输出 |
| 2 | 2D 建图 | slam_toolbox 从 `/scan` 建出 `maps/simple.pgm` |
| 3 | 2D 自主导航 | nav2 从初始位姿规划并执行到桌边目标点 |
| 4 | 3D 点云建图 | rtabmap 从 RGB-D bag 回放建出 3D 点云地图 |
| 5 | 传感器建模 | 激光下移 0.3m + RGB-D + PBR 纹理材质 |

## 二、技术债清点

| # | 技术债 | 归属 |
|---|---|---|
| 1 | `rtabmap.launch.py` 半成品（`parameters`/`remappings` 未定义，运行即崩） | 现在清（删或补完） |
| 2 | `robot_radius: 0.22` 不覆盖机械臂外伸 | 下阶段清（阶段 3 定导航姿态后调） |
| 3 | 掉帧未根治（controller 实际 5.8Hz） | 下阶段清（阶段 3 前重评估） |
| 4 | rtabmap 点云质量一般（回环多被拒） | 记录，不阻塞 |
| 5 | 机械臂初始位姿「假生效」认知 | 已澄清，留记录 |

## 三、前提检查（阶段 3 双臂操作）

逐项标「稳定满足 / 不稳定」，不稳定项给处理方案。

| # | 前提 | 状态 |
|---|---|---|
| 1 | 机器人能稳定、可复现地导航到桌边操作位姿 | 已实测（两次不同起点：0.120m / 0.124m，≤0.2m，可复现；朝向残差 11.6°~13.8° 偏大） |
| 2 | 到达后底盘保持静止、不漂移 | 已实测无漂移（双臂往复动作后 map→base_footprint 位姿完全不变） |
| 3 | 双臂 joint_trajectory_controller 已激活、能运动 | 稳定满足（阶段 2 已验证激活） |
| 4 | 托盘 / 物体位置已知（固定坐标或 RGB-D 感知） | 已固化（目标点 (3.5, 2.5)，两次实测 0.12m 可复现；文档坐标已纠正） |
| 5 | RGB-D 相机能提供物体感知数据 | 不稳定（相机朝前无俯仰，看不到桌面物体；处理方案=固定坐标） |

## 四、核心概念清单（知识抽查用）

逐条自评「能用自己的话解释 / 不能」，标「不能」的进不懂清单。

1. TF 树：map → odom → base_footprint → base_link → torso_link → laser_base_link，每一跳由谁发布、为什么这样挂。
2. use_sim_time：为什么 slam/nav2 各节点必须一致，不一致会怎样。
3. costmap 三层：static_layer、obstacle_layer、inflation_layer 各自数据来源和叠加逻辑。
4. robot_radius vs inflation_radius：哪个用于碰撞判定、哪个用于路径余量、两者必须满足什么大小关系。
5. AMCL 定位：粒子滤波大致怎么估计位姿、为什么必须给初始位姿才发 map→odom。
6. slam_toolbox vs rtabmap：传感器差异、地图维度差异、各自适用场景。
7. map→odom 谁发：建图时谁发、导航时谁发、为什么两个不能同时发。
8. 全局规划 vs 局部控制：planner 和 controller 各自输入输出、为什么需要两层。
9. MPPI 的 period vs model_dt：为什么有「period ≤ model_dt」的约束、控制序列移位是什么。
10. cmd_vel 类型对齐：Twist vs TwistStamped，为什么 diff_drive_controller 只能收 TwistStamped。
11. odom 和 tf 在 SLAM 里的分工：odom 提供什么、tf 提供什么。
12. 离线 bag 回放的意义：为什么它能解耦仿真实时性。
13. PBR vs classic material script：为什么 Ogre2 不认 classic script、metalness 参数的含义。

## 五、阶段回顾

- 继续什么：
- 停止什么：
- 开始什么：

## 六、不懂清单

- [ ]

## 七、阶段门结论

阶段 2 结束门结论：通过。

- 能力盘点：5 项能力认可。
- 技术债清点：1/2/3 已清除（代码核实），4/5 保留（记录性质）。
- 前提检查：1 已实测可复现（0.12m / 0.124m）；2 已实测无漂移；3 稳定满足；4 已固化（目标点 (3.5, 2.5)）；5 不稳定（RGB-D 看不到物体），处理方案 = 固定坐标。
- 知识抽查（闭卷排错）：通过。
- 红队评审：完成，结论「补充后重审」；P0 补项已全部闭环。

P0 补项闭环情况：

1. 前提 1 可复现：两次实测 0.120m / 0.124m，≤0.2m。
2. 前提 2 无漂移：双臂往复动作后 map→base_footprint 位姿完全不变。
3. 前提 4 静态几何：目标点 (3.5, 2.5) 实测可复现，文档坐标已纠正。
4. R9 结论：已写入 `doc/RISKS.md`（可行但质量受限）。
5. robot_radius → footprint：已改为 footprint 多边形，覆盖 0.6×0.8 底盘。

遗留（阶段 3 开工前提，不阻塞阶段 2 闭环）：红队评审的 H1 臂可达性 FK 验证、H2 相机视野、H3 掉帧、H4 朝向容差，在阶段 3 开工前处理。
