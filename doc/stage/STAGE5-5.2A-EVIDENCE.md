# 5.2A 工程化底座运行证据

代码版本说明（2026-12-16）：当前 HEAD 为 `6198c75`，当前 source_tree_sha256 为 `fd6292b3b94e6821792b5453b0c56d37fb0988d3cb84bd79e75cfc264eee44fd`。A/B 运行归档生成于 `b6ad0f6`；`6198c75` 相对 `b6ad0f6` 只改 CI 配置、package 依赖和注释/格式，运行行为不变。

日期：2026-12-16（Asia/Shanghai）

## 1. 固定基线 A/B 运行

入口：

```bash
python3 scripts/stage4_run.py --tier B
python3 scripts/stage4_run.py --tier A
```

运行环境为 Jazzy、Gazebo Sim 8.15.0、MoveIt2 2.12.4。两次运行都使用正式模式，技能前缀为 `/biadapt_internal`，未启动 planner，执行器通过 `/execute_skill_sequence` 执行固定 8 步序列。

| 指标 | B 档 | A 档 |
|---|---|---|
| run_id | `s5-stage4-20261216T072908Z-6b2f04` | `s5-stage4-20261216T073002Z-c1fff7` |
| 结果 | success=true，step_id=7 | success=true，step_id=7 |
| rosbag 时长 | 22.309 s | 24.146 s |
| rosbag 大小 | 61,766,784 B | 9,066,887 B |
| rosbag 速率 | 2.769 MB/s | 0.375 MB/s |
| RTF | 0.896 | 0.828 |
| 系统 CPU 平均 | 46.3% | 47.94% |
| RGB-D 图像帧率 | 4.39 fps | 未录制，0 |
| 关节状态周期中位数 | 0.01 s | 0.01 s |
| 关节状态 p99 抖动 | 0.004 s | 0.004 s |
| 检测延迟 | 未实现（5.5） | 未实现（5.5） |
| action wall | 31.277 s | 26.874 s |

两次运行的目录分别是：

- `.myfile/Archive/s5-stage4-20261216T072908Z-6b2f04/`
- `.myfile/Archive/s5-stage4-20261216T073002Z-c1fff7/`

每个目录都包含 `manifest.yaml`、`params.yaml`、`params/`、`env.txt`、`git.txt`、`data_sources.yaml`、`results.json`、`perf.json`、`bag/`、`logs/`、`contact.jsonl` 和 `truth_eval/`。`goal_id`、`run_id` 和 `step_id` 在 executor 的结果和反馈中一致。

## 1.1 批量运行与分类

批量入口：

```bash
python3 scripts/stage4_run.py --repeat 2 --tier A
```

批量汇总为 `.myfile/Archive/batch-20261216T082445Z.yaml`，两个子运行的 `git_sha` 为 `b6ad0f6`，`source_tree_sha256` 为 `e66cec49...`。两次独立运行的目录为：

- `.myfile/Archive/s5-batch-20261216T082445Z-01-eb88ca/`：`status=failure`，失败在 `dual_arm_pick` 的 `openGripper` 等待，写入 `failure.json`。
- `.myfile/Archive/s5-batch-20261216T082445Z-02-dbe29c/`：`status=success`，完成 8 步，写入 `results.json`。
- `.myfile/Archive/s5-stage4-20261216T082701Z-7d585c/`：当前提交下的 B 档单次运行，`status=success`。

运行前预检写入 `preflight.yaml`；运行使用新启动的运行栈作为重置，检查必需文件和残留运行时节点。旧批次中残留节点导致的无效运行保存在 `s5-batch-20261216T081523Z-*`，带 `invalid.json`。当前提交下批量首次运行仍遇到 openGripper 超时，说明固定基线的接触/夹持等待仍有 D49 相关波动，不能把一次成功当作稳定夹持证据。5.2A 验收 #8 按 D67 接受一次成功的 A/B smoke 作为回归证据；`openGripper`/`closeGripper` 失败继续归 5.6/D49，5.2A 不声明固定基线稳定。

## 2. 对 5.1 失败的复核结论

5.1 试运行使用 C 档全话题录制，在 `closeGripper` 等待处失败。5.2A 的 A/B 档运行都执行完了 8 步固定序列，且不再出现该失败。

该结果说明 D66 的 A/B 正式档在本轮环境足以完成固定示教基线；不能据此把 C 档失败关闭，也不能据此认为 D49 的接触、夹持力和稳定保持判据已经实现。D49 仍归 5.6，C 档仍只用于调试。

## 3. launch 到 executor 的 run_id 回退

`run.launch.py` 已显式把 `run_id` 传给 orchestrator 的 executor 与 planner。用空 `ExecuteSkillSeq.Goal.run_id` 发送 `wait` 序列时，executor 结果与反馈中的 `run_id` 都是启动参数 `verify-launch`，证明回退路径生效。

## 4. D66 配额复核

README 与 D66 的 A/B/C 速率是 5.1 试运行值。5.2A 基线复测得到 A 档 0.375 MB/s、B 档 2.769 MB/s。按 B 档计算，600 s 约 1.55 GiB，低于单次 2 GiB；400 GiB 总量可支撑约 43.1 小时 B 档。B 档实测值比 D66 的 2.55 MB/s 高约 8.6%，配额结论不改变，正式 N 仍只用 A/B；5.7/5.8 冻结性能门禁时复核该速率。

## 5. 真值隔离静态检查

`tests/test_truth_isolation.py` 扫描运行时 launch 中的 `parameter_bridge` 参数，拒绝桥接 `/world/.../pose/info`、`/world/.../dynamic_pose/info`、`/world/.../contact`、`ground_truth` 等真值话题。`/world/biadapt/clock` 作为仿真时钟被明确排除。当前运行时 launch 通过检查。

## 6. LLM 元数据与 mock

- `DeepSeekClient` 记录 `model`、`response_id`、`request_time`、`latency_ms`、`prompt_tokens`、`completion_tokens`、`total_tokens`、`finish_reason` 和 `temperature`。
- `planner_node.plan` 记录 `LLM_METADATA`，包含 `run_id`、`goal_id`、`prompt_version`、`prompt_hash`、`schema_version`、`schema_hash` 和 `temperature`。
- `test_llm_replay.py` 使用固定响应 `LLMClient`，不访问外网；`test_llm_metadata.py` 使用 fake response。
- CI 中只运行 mock/fake，不读取 API key。

## 6.1 本地测试证据

测试输出保存在 `.myfile/Archive/test-evidence-20261216T081921Z/`：

- `orchestrator-functional.txt`：50 passed
- `skill-contract.txt`：2 passed
- `flake8.txt`：0 条
- `pep257.txt`：No problems found
- `top-level-tests.txt`：12 passed
- `docs-check.txt`：agent docs checks passed

GitHub Actions 在 `6198c75` 上通过：`ros2` <https://github.com/BaEQiuZhu98/ros-hotplug-by-dsh/actions/runs/49759979528>；`agent-docs` <https://github.com/BaEQiuZhu98/ros-hotplug-by-dsh/actions/runs/49759979589>。本地测试证据见 `runs.md` 的 5.2A 段：64 tests、0 failures、1 skipped。

## 7. 已知缺口

- 规划器实际启动仍需要 `DEEPSEEK_API_KEY`；固定基线不调用 LLM。
- 独立真值评测入口、检测延迟和接触真值校验仍待 5.5/5.10 补齐；运行时真值桥接静态检查、启动时从实际 bridge 配置派生的数据源清单和运行时节点订阅检查已落地。
- 正式模式仍暴露 MoveIt2 `/move_action` 和 `/world_state`；技能、`/skill_set` 和 `/config_skill` 已私有化。该入口收敛和调试审计按 D67 由 5.3 承接。
