from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_agent_docs as checker  # noqa: E402


def make_card(checked: bool = False, include_dod: bool = True) -> str:
    mark = "x" if checked else " "
    lines = [
        "# 任务 5.1：测试任务",
        "",
        "## 1. 为什么做",
        "x",
        "## 2. 在整机项目中的作用",
        "x",
        "## 3. 输入",
        "x",
        "## 4. 输出",
        "x",
        "## 5. 边界与风险",
        "x",
        "## 6. 验收方式",
        "x",
        "## 7. 详细步骤",
        "x",
        "## 8. 理解验证问题",
        "x",
        "## 9. 下一步",
        "x",
    ]
    if include_dod:
        lines.extend(
            [
                "## 10. 完成定义（DoD）",
                f"- [{mark}] 输出达成（测试）",
                f"- [{mark}] 验收达成（测试）",
                f"- [{mark}] 理解验证题已答",
                f"- [{mark}] 三句话复盘已写",
            ]
        )
    return "\n".join(lines) + "\n"


class CheckerTests(unittest.TestCase):
    def test_plan_stage_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "doc").mkdir()
            (root / "doc/PLAN.md").write_text(
                "## 五、阶段规划（2 个大阶段）\n### 阶段 1：a\n### 阶段 2：b\n",
                encoding="utf-8",
            )
            self.assertEqual(checker.check_plan_stage_count(root), [])
            (root / "doc/PLAN.md").write_text(
                "## 五、阶段规划（3 个大阶段）\n### 阶段 1：a\n### 阶段 2：b\n",
                encoding="utf-8",
            )
            self.assertTrue(checker.check_plan_stage_count(root))

    def test_task_card_sections_and_dod(self) -> None:
        self.assertEqual(checker.check_task_card(make_card(), "未开始"), [])
        self.assertTrue(checker.check_task_card(make_card(include_dod=False), "未开始"))

    def test_completed_task_requires_checked_dod(self) -> None:
        self.assertTrue(checker.check_task_card(make_card(checked=False), "已完成"))
        self.assertEqual(checker.check_task_card(make_card(checked=True), "已完成"), [])

    def test_path_reference_must_exist(self) -> None:
        root = ROOT
        self.assertEqual(checker.check_path_refs(root, "`doc/PLAN.md`", "test"), [])
        self.assertTrue(checker.check_path_refs(root, "`doc/PLAX.md`", "test"))

    def test_emoji_and_process_markers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "doc").mkdir()
            (root / "AGENTS.md").write_text("有 emoji 😀、原本以为，原阶段 5。\n", encoding="utf-8")
            (root / ".dsh/skills/stage-review").mkdir(parents=True)
            (root / ".dsh/skills/stage-review/SKILL.md").write_text("测试\n", encoding="utf-8")
            failures = checker.check_live_emoji_and_process(root)
            self.assertTrue(any("图形符号" in item for item in failures))
            self.assertTrue(any("过程性表述" in item for item in failures))

    def test_adr_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "doc").mkdir()
            (root / "doc/DECISIONS.md").write_text(
                "### D1 a\n### D2 b\n", encoding="utf-8"
            )
            self.assertEqual(checker.check_adr_sequence(root), [])
            (root / "doc/DECISIONS.md").write_text(
                "### D1 a\n### D3 b\n", encoding="utf-8"
            )
            self.assertTrue(checker.check_adr_sequence(root))

    def test_task_id_with_letter_suffix(self) -> None:
        card = make_card().replace("# 任务 5.1：", "# 任务 5.2A：")
        self.assertEqual(checker.check_task_card(card, "未开始"), [])

    def test_stage5_next_order_follows_tasks_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "doc/tasks").mkdir(parents=True)
            (root / "doc/TASKS.md").write_text(
                "| 5.1 | 规则 | 未开始 |\n"
                "| 5.2A | 前期 | 未开始 |\n"
                "| 5.3 | 状态 | 未开始 |\n"
                "| 5.2B | 收尾 | 未开始 |\n",
                encoding="utf-8",
            )
            def card(name: str, nxt: str) -> None:
                (root / f"doc/tasks/{name}.md").write_text(
                    f"# 任务 {name}：测试\n\n## 9. 下一步\n进入 {nxt}。\n",
                    encoding="utf-8",
                )
            card("5.1", "5.2A")
            card("5.2A", "5.3")
            card("5.3", "5.2B")
            card("5.2B", "5.10")
            self.assertEqual(checker.check_stage5_next_steps(root), [])
            card("5.2A", "5.2B")
            self.assertTrue(checker.check_stage5_next_steps(root))

    def test_current_repository_passes(self) -> None:
        failures, _warnings = checker.run_checks(ROOT)
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
