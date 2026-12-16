# 阶段 5 发布清单初稿

生成日期：2026-12-16（Asia/Shanghai）

## 1. 代码与构建

| 项 | 值 |
|---|---|
| git commit | `6198c7573cd977a513829275919212a4173628fd` |
| 分支 | `BiAdapt` |
| 工作树说明 | 5.2A 代码已提交到 `6198c75`；本清单和证据文档的后续修订尚未提交；A/B 运行归档生成于 `b6ad0f6`，`6198c75` 只改 CI、package 依赖和注释/格式 |
| 归档根目录 | `.myfile/Archive` |
| 固定基线入口 | `scripts/stage4_run.py` |
| 当前源树哈希 | `fd6292b3b94e6821792b5453b0c56d37fb0988d3cb84bd79e75cfc264eee44fd` |
| 构建命令 | `colcon build --packages-select biadapt_skill biadapt_description biadapt_moveit_config biadapt_move_group biadapt_orchestrator` |

## 2. 运行环境

| 组件 | 版本 |
|---|---|
| ROS 2 | Jazzy（`ros-jazzy-ros-base` 0.11.0） |
| Gazebo Sim | 8.15.0 |
| MoveIt2 | 2.12.4 |
| ros2_control | controller_manager 4.50.0 |
| ros_gz | 1.0.25 |
| OpenCV | 4.6.0 |
| Python | 3.12.3 |
| 验证显示环境 | `DISPLAY=:0`，无独立真值桥接 |

## 3. 配置与模型

| 项 | 位置 |
|---|---|
| 控制器配置 | `biadapt_ws/src/biadapt_description/config/biadapt_controller.yaml` |
| 技能契约 | `biadapt_ws/src/biadapt_skill/config/biadapt_skill.yaml` |
| 规划器配置 | `biadapt_ws/src/biadapt_orchestrator/config/planner.yaml` |
| MoveIt2 配置 | `biadapt_ws/src/biadapt_moveit_config/config/` |
| 运行启动 | `biadapt_ws/src/biadapt_description/launch/run.launch.py` |
| 模型与场景 | `biadapt_ws/src/biadapt_description/config/`、`urdf/` |
| 阈值台账 | `doc/stage/STAGE5-THRESHOLDS.md` |

## 4. 5.2A 证据

| 项 | 文件 |
|---|---|
| 5.2A 运行证据 | `doc/stage/STAGE5-5.2A-EVIDENCE.md` |
| A 档单次运行 | `.myfile/Archive/s5-stage4-20261216T073002Z-c1fff7/`（旧提交）、`.myfile/Archive/s5-batch-20261216T082445Z-02-dbe29c/`（当前提交） |
| B 档单次运行 | `.myfile/Archive/s5-stage4-20261216T082701Z-7d585c/` |
| A 档批量运行 | `.myfile/Archive/s5-batch-20261216T082445Z-01-eb88ca/`、`s5-batch-20261216T082445Z-02-dbe29c/` |
| 批量汇总 | `.myfile/Archive/batch-20261216T082445Z.yaml` |
| 本地测试证据 | `.myfile/Archive/test-evidence-20261216T081921Z/` |
| 真值隔离静态检查 | `tests/test_truth_isolation.py` |
| CI | `.github/workflows/ros2.yml`、`.github/workflows/agent-docs.yml`；`6198c75` 均通过 |

## 5. 发布前仍需处理

- 把 5.2A 的代码、文档和测试提交后，重新生成 git sha。
- 冻结 5.7/5.8 的性能门禁和 5.5 的检测延迟，并更新阈值台账版本与哈希。
- 5.5、5.6 的接触判据、5.7 的真实导航和 5.8 的注入测试完成后，替换初测数据和已知限制。
- 若正式模式要求禁止底层 `/move_action`，先完成 5.3 的入口收敛，再更新本清单。
