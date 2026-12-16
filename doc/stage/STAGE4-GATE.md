# 阶段 4 阶段门：LLM 任务规划（无故障）

阶段门确认四件事：能力可复用、下一阶段前提稳定满足、无隐藏技术债、知识真掌握。按五步执行：能力盘点、前提检查、技术债清点、知识抽查、红队评审。

## 0. 阶段回顾（作为能力盘点与技术债清点的输入）

### 继续（Keep）

- 每步一个可复现验收（4.1-4.4 均有 runs 归档）。
- 关键决策先查主流/官方源码再落地（D37 不做 CollisionObject、D38 供应商解耦、`controller_manager/activity` topic）。
- 代码审查 + 答题复盘闭环（4.1-4.4 均走 stage-review）。

### 停止（Stop）

- 为赶进度简化方案：4.3 曾想「service 只规划 + 外部脚本执行」，被指出会返工后改为 `/plan_and_execute` action 一体化。
- 过度设计：世界状态曾想把「位姿/夹爪/controller」全塞进 `WorldState.msg`，后收敛为只放派生状态。
- 改业务配置：导师直接改 `biadapt_skill.yaml`，违反边界，已恢复并改为「给改法、由学员执行」。

### 开始（Start）

- 接口定好前先看后续阶段（4.3 的 `context_json`/`current_index`/`failed_skill` 按阶段 6/7 需求定）。
- 阶段 6 前置设计项（故障注入接口、残差特征）在阶段 6 任务卡开头钉死。

### 不懂清单（阶段 4 遗留疑问）

- LLM 模型版本/温度对规划稳定性的量化影响？
- 世界状态「持续动态」的更新延迟（activity、`/world_state`）是否影响阶段 6 的「N 步内检测」？
- 阶段 6 的残差检测接口（订阅哪些 topic、在哪里计算）？
- `single_arm_pick` 的物理实现与 `composite` 对象语义如何对齐？

## 1. 能力盘点

| 能力 | 载体 | 复用场景 |
|---|---|---|
| 技能接口化 | 7 个 action（`dual_arm_pick/release/reset/vertical/navigate/wait/single_arm_pick`）+ `SkillResult` | 阶段 6 技能复用 |
| 技能契约 | `biadapt_skill.yaml` + `SkillContract.msg` | 阶段 6/7 契约 |
| 注册表 | `/skill_set` topic（transient local）+ `config_skill` service | 阶段 6 故障移除、阶段 7 DSH 工具集 |
| 执行器 | `/execute_skill_sequence` action + 前置门禁 + 状态追踪 | 阶段 6/7 复用 |
| 规划器 | `/plan_and_execute` action + LLM 抽象 + 两层校验 + 重试 | 阶段 6 重规划、阶段 7 DSH 前端替换 |
| 世界状态 | `/world_state` + activity + `/skill_set` 动态订阅 | 阶段 6 残差检测的「预期状态」 |
| LLM 解耦 | `LLMClient` + `DeepSeekClient` + `make_llm_client` | 阶段 7 换 DSH 前端 |

## 2. 前提检查（阶段 5/6 硬前提）

阶段 6 要求「注入左臂关节卡死，残差检测发现故障，LLM 消费信号重规划（单手夹把手 + 举高放下），完成任务」。

| 检查项 | 现状 | 结论 |
|---|---|---|
| 故障注入接口（哪个节点/话题/关节） | 未定义，阶段 6 前置设计项 | 不稳定，阶段 6 任务卡开头钉死 |
| 残差检测（预期 vs 实测） | 世界状态持续动态；残差特征/阈值未定义 | 部分满足，阶段 6 设计 |
| 重规划入口 | `/plan_and_execute` + `context_json` 已定 | 满足 |
| 技能移除 | `config_skill` + `/skill_set` 推送 | 满足 |
| `single_arm_pick` action server | 未注册（4.3 遗留） | 不满足，阶段 5（5.6）处理 |
| `single_arm_pick` 物理实现 | 打桩（直接返回 success） | 不满足，阶段 5（5.6）实现 |
| 物体对象语义 | yaml `dual_arm_pick` 是 `cube`，`single_arm_pick` 是 `composite`，与 D25/D33「组合物体」不一致 | 不满足，阶段 5（5.3）前统一 |
| 场景（组合物体 + 0.6m 桌） | 满足（D25/D33） | 满足 |

结论：阶段 5 与阶段 6 的硬前提有 3 项不满足（`single_arm_pick` 注册、物理实现、对象语义），由阶段 5 的 5.3/5.6 处理；阶段 6 的故障注入与残差设计另在阶段 6 开始前钉死。均不阻塞阶段 4 关门。

## 3. 技术债清点

| 技术债 | 影响 | 归属 |
|---|---|---|
| `single_arm_pick` action server 未注册 | 阶段 6 重规划执行失败 | 阶段 5（5.6） |
| `single_arm_pick` 物理打桩 | 阶段 6 单手任务无法真跑 | 阶段 5（5.6） |
| `cube` vs `composite` 对象语义不一致 | LLM 可能生成「对象不匹配」的技能 | 阶段 5（5.3）前统一（改 yaml 或 action 枚举） |
| `released_object` → `OBJ_INIT`（应为 `OBJ_REACHABLE`） | 「release 后 pick」前置失败（4.4 已暴露） | 阶段 5（5.3）前修 |
| `_check_stub`（`map_loaded`、`localization_converged`）恒 True | 导航前置检查无效 | 阶段 5（5.7） |
| `navigate_to_pose` 打桩 | 导航进序列不真实 | 5.7 |
| `planner_node.py` 功能混杂（规划/校验/执行/世界状态） | 维护成本 | 阶段 7 拆 DSH 前端时重构 |
| 打桩 `navigate_to_pose` 保留 `target_object_reachable` effect | `HANDLING` 下二次 `pick` 可被导航重置状态后执行（4.4 禁用段已出现） | 已知问题，记录不修；阶段 5（5.7）真实导航后失效 |
| `instruction_` 重试累积错误 | 多次重试提示词膨胀 | 阶段 6 前修（低） |
| 提示词示例 1 含 `navigate_to_pose`（打桩） | 可能误导 | 低，阶段 6 前修 |
| 调试日志（prompt/result 的 `json.dumps`） | 日志量大 | 低，随时删 |
| `SkillManage`/`WorldStateManage`/`PlannerNode` 责任边界 | 三者都订阅 `/skill_set`、`/world_state`，职责重叠 | 阶段 7 重构 |

## 4. 知识抽查（闭卷排错，不得查资料）

1. 「LLM 输出 `wait` 的 `duration`」报 `unknown field duration`，根因在哪一层？修法有哪两种？各有什么代价？
2. 规划器 `execute_cb` 是 `async def`，若它 `return None` 而不是 `return result`，客户端为什么会崩？正确写法是什么？
3. 「移除 `wait` 后规划器输出不含 `wait`」，这条链路经过哪些节点/接口？为什么 4.3 的「规划失败重试」没有验证这条？
4. 「穿插动作后 `obj_state=2`，再 `pick` 失败」，根因是什么？状态机该怎么修？
5. 「`single_arm_pick` 的 `action server unavailable`」的根因在哪？为什么「规划器能生成它」但「执行器找不到 server」？

**批改结果**：第 3、5 题通过；第 1、2、4 题首答不完整/方向错，重答后通过（第 4 题首答「or」会允许已持有再 pick，修正为 `target_object_reachable AND NOT holding_object`）。**5/5 通过。**

## 5. 红队评审（结论）

红队独立评审结论：**补充后重审**（`doc/stage/STAGE4-RED-TEAM.md`，历史快照，导师不改写）。

四个 P0：
1. 4.4 第三次运行在 `dual_arm_vertical up` 失败（`moveDualLift failed`，根因 `CheckStartStateCollision` 空夹自碰），`runs.md:1024-1028` 在失败前截断，「3 次均成功」不成立。
2. `executor_node.py:29`、`planner_node.py:50` 的 `ActionServer` 未传 `cancel_callback`，rclpy 默认 `REJECT`，`is_cancel_requested` 不可达，4.2 的「动态取消」实际是运行中禁用技能。
3. 世界状态不是物理状态：打桩 `navigate_to_pose` 的 `target_object_reachable` 被当作状态重置，`obj_state=2` 下执行了第二次 `pick`；`released_object` 前置是 stub，`move_away_object` 无 handler，无物体位姿/掉落判据。
4. 阶段门 5 道闭卷题无答案、5 项通过条件未勾选，4.4 已标「已完成」。

方向性能力未被否定（五份契约、QoS、嵌套 `SkillResult`、`Wait.duration` 与 yaml 一致、API key 不入仓库、无阶段 6 超范围实现），不判「不通过」。

## 6. 通过条件

- [x] 阶段内所有任务验收通过（4.1-4.4 已完成；4.4 三次穿插均成功，三段归档 `1797048011`、`1797048041`、`1797048059`，无 ERROR）
- [x] 下一阶段硬前提稳定满足或有处理方案（3 项不满足，均有归属）
- [x] 技术债清点完成且有归属（表见第 3 节）
- [x] 闭卷排错题通过（5/5，见第 4 节）
- [x] 红队评审完成（补充后重审；P0-1 已闭环，P0-2/P0-3 归阶段 5 的 5.3）

阶段 4 阶段门通过（2026-12-12）。条件：P0-2（`cancel_callback`）与 P0-3（状态转移表/打桩副作用）归阶段 5 的 5.3；「物理保持」本阶段不验证，归阶段 5 的 5.6/5.10。
