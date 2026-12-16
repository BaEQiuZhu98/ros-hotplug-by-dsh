#!/usr/bin/env python3
"""Check mechanics that replace agent-facing documentation rules.

Pre-registered acceptance rules for agent-facing text:
1. Automation first: a mechanically checkable rule lives here or in a test, not in prose.
2. One source of truth: duplicated rules are removed; canonical documents are referenced.
3. Context budget: always-loaded instruction files have a byte ceiling.
4. Evidence: only rules with observed failure modes or recurring use are kept.
5. Stable references: live instruction files may not point at missing files.
6. History is not rewritten: legacy task cards predating the rule are warned, not failed.

The script intentionally checks only mechanical invariants. It does not judge
whether an ADR is technically correct, whether a task was actually performed,
or whether an answer is substantively good.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = (
    "AGENTS.md",
    ".dsh/skills/stage-review/SKILL.md",
    "doc/PLAN.md",
    "doc/TASKS.md",
    "doc/DECISIONS.md",
    "doc/RISKS.md",
    "doc/ANSWER-REVIEW.md",
    "doc/tasks/TEMPLATE.md",
)

TASK_SECTIONS = (
    "1. 为什么做",
    "2. 在整机项目中的作用",
    "3. 输入",
    "4. 输出",
    "5. 边界与风险",
    "6. 验收方式",
    "7. 详细步骤",
    "8. 理解验证问题",
    "9. 下一步",
    "10. 完成定义（DoD）",
)

DOD_KEYS = ("输出达成", "验收达成", "理解验证题已答", "三句话复盘已写")

PROCESS_MARKERS = (
    "原本以为",
    "后来发现",
    "修正了上一版",
    "这一版改成",
    "实际上",
    "原阶段",
    "顺延为",
    "旧编号",
    "编号对照",
    "阶段编号说明",
)

EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]"
)

PATH_SPAN_RE = re.compile(r"`([^`\n]+)`")

# Ceilings for the two instruction files that are loaded without being read.
MAX_BYTES = {
    "AGENTS.md": 4500,
    ".dsh/skills/stage-review/SKILL.md": 5000,
}

# The checker starts enforcing the task-card format at the stage that introduced it.
STRICT_TASK_STAGE = 5


def _read(root: Path, rel: str) -> str:
    return (root / rel).read_text(encoding="utf-8")


def _live_docs(root: Path) -> list[Path]:
    docs = [root / "AGENTS.md", root / ".dsh/skills/stage-review/SKILL.md"]
    docs.extend(sorted((root / "doc").rglob("*.md")))
    return [p for p in docs if p.exists()]


def _sections(text: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"^## (.+)$", text, re.M)]


def _task_rows(task_text: str) -> dict[str, tuple[str, str]]:
    rows: dict[str, tuple[str, str]] = {}
    for line in task_text.splitlines():
        m = re.match(r"^\|\s*(\d+\.\d+[A-Z]?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", line)
        if m:
            rows[m.group(1)] = (m.group(2).strip(), m.group(3).strip())
    return rows


def _dod_items(card_text: str) -> list[tuple[str, str]] | None:
    m = re.search(
        r"^## 10\. 完成定义（DoD）\s*$(.*?)(?=^## |\Z)",
        card_text,
        re.M | re.S,
    )
    if not m:
        return None
    return re.findall(r"^- \[([ x])\] (.+)$", m.group(1), re.M)


def check_required_files(root: Path) -> list[str]:
    failures = []
    for rel in REQUIRED_FILES:
        if not (root / rel).is_file():
            failures.append(f"必需文件缺失: {rel}")
    return failures


def check_skill_frontmatter(root: Path) -> list[str]:
    path = root / ".dsh/skills/stage-review/SKILL.md"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    failures = []
    for needle in ("name: stage-review", "description:", "whenToUse:", "user-invocable: true"):
        if needle not in text:
            failures.append(f"skill frontmatter 缺少: {needle}")
    return failures


def check_budget(root: Path) -> list[str]:
    failures = []
    for rel, ceiling in MAX_BYTES.items():
        path = root / rel
        if path.is_file():
            size = path.stat().st_size
            if size > ceiling:
                failures.append(f"指令文件超出预算: {rel} {size} > {ceiling} bytes")
    return failures


def check_plan_stage_count(root: Path) -> list[str]:
    text = _read(root, "doc/PLAN.md")
    m = re.search(r"阶段规划（(\d+) 个大阶段）", text)
    if not m:
        return ["doc/PLAN.md 缺少「阶段规划（N 个大阶段）」"]
    expected = int(m.group(1))
    stages = [int(x) for x in re.findall(r"^### 阶段 (\d+)：", text, re.M)]
    failures = []
    if stages != list(range(1, expected + 1)):
        failures.append(
            f"doc/PLAN.md 阶段标题与声明数量不一致: 声明 {expected}，实际 {stages}"
        )
    return failures


def check_adr_sequence(root: Path) -> list[str]:
    text = _read(root, "doc/DECISIONS.md")
    ids = [int(x) for x in re.findall(r"^### D(\d+)\b", text, re.M)]
    if not ids:
        return ["doc/DECISIONS.md 未解析到 ADR 编号"]
    if ids != list(range(1, max(ids) + 1)):
        return [f"doc/DECISIONS.md ADR 编号不连续或有重复: {ids}"]
    return []


def check_path_refs(root: Path, text: str, label: str) -> list[str]:
    failures = []
    for token in PATH_SPAN_RE.findall(text):
        token = token.strip()
        if not token.startswith(("doc/", ".dsh/", "scripts/", "tools/")):
            continue
        if any(ch in token for ch in "<>*"):
            continue
        if not (root / token).exists():
            failures.append(f"{label} 引用了不存在的路径: {token}")
    return failures


def check_live_emoji_and_process(root: Path) -> list[str]:
    failures = []
    for path in _live_docs(root):
        text = path.read_text(encoding="utf-8")
        hits = sorted(set(EMOJI_RE.findall(text)))
        if hits:
            failures.append(f"{path.relative_to(root)} 含图形符号: {''.join(hits)[:20]}")
        for marker in PROCESS_MARKERS:
            if marker in text:
                failures.append(f"{path.relative_to(root)} 含过程性表述: {marker}")
    return failures


def check_task_card(card_text: str, status: str) -> list[str]:
    failures = []
    headings = _sections(card_text)
    for required in TASK_SECTIONS:
        if not any(h == required or h.startswith(required + "（") for h in headings):
            failures.append(f"任务卡缺少章节: {required}")
    if not re.search(r"^# 任务 \d+\.\d+[A-Z]?：", card_text, re.M):
        failures.append("任务卡标题不是「# 任务 X.Y：...」")
    items = _dod_items(card_text)
    if items is None:
        failures.append("任务卡缺少「10. 完成定义（DoD）」")
        return failures
    labels = [label for _, label in items]
    for key in DOD_KEYS:
        if not any(label.startswith(key) for label in labels):
            failures.append(f"DoD 缺少条目: {key}")
    if len(items) != len(DOD_KEYS):
        failures.append(f"DoD 条目数不是 4: {len(items)}")
    if status == "已完成" and any(mark != "x" for mark, _ in items):
        failures.append("TASKS 标为已完成，但 DoD 仍有未勾选项")
    return failures


def check_stage5_next_steps(root: Path) -> list[str]:
    failures: list[str] = []
    rows = _task_rows(_read(root, "doc/TASKS.md"))
    ordered = [task_id for task_id in rows if task_id.startswith("5.")]
    for current, next_id in zip(ordered, ordered[1:]):
        card = root / "doc/tasks" / f"{current}.md"
        if not card.is_file():
            continue
        text = card.read_text(encoding="utf-8")
        m = re.search(r"^## 9\. 下一步\s*(.*?)(?=^## |\Z)", text, re.M | re.S)
        if not m or next_id not in m.group(1):
            failures.append(f"{card.name} 的下一步未指向 {next_id}")
    return failures


def check_task_cards(root: Path) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    warnings: list[str] = []
    rows = _task_rows(_read(root, "doc/TASKS.md"))
    cards = {
        p.stem: p
        for p in (root / "doc/tasks").glob("[0-9]*.*.md")
        if re.fullmatch(r"\d+\.\d+[A-Z]?", p.stem)
    }
    for card_id in sorted(cards):
        major = int(card_id.split(".")[0])
        status = rows.get(card_id, ("", ""))[1]
        if major < STRICT_TASK_STAGE:
            if status == "已完成":
                text = cards[card_id].read_text(encoding="utf-8")
                items = _dod_items(text)
                if items is None:
                    warnings.append(f"历史任务卡缺少 DoD: {card_id}")
                elif any(mark != "x" for mark, _ in items):
                    warnings.append(f"历史任务卡 DoD 未勾选但状态已完成: {card_id}")
            continue
        if card_id not in rows:
            failures.append(f"任务卡未登记到 TASKS.md: {card_id}")
            continue
        failures.extend(
            f"{card_id}: {item}"
            for item in check_task_card(cards[card_id].read_text(encoding="utf-8"), status)
        )
    for task_id, (_, status) in sorted(rows.items()):
        if int(task_id.split(".")[0]) < STRICT_TASK_STAGE:
            continue
        if task_id not in cards and "并入" not in status and "转移" not in status:
            failures.append(f"TASKS.md 中的任务缺少任务卡: {task_id}")
    return failures, warnings


def run_checks(root: Path = ROOT) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    failures.extend(check_required_files(root))
    failures.extend(check_skill_frontmatter(root))
    failures.extend(check_budget(root))
    failures.extend(check_plan_stage_count(root))
    failures.extend(check_adr_sequence(root))
    failures.extend(check_live_emoji_and_process(root))
    failures.extend(check_stage5_next_steps(root))
    failures.extend(
        check_path_refs(root, _read(root, "AGENTS.md"), "AGENTS.md")
        if (root / "AGENTS.md").is_file()
        else []
    )
    skill = root / ".dsh/skills/stage-review/SKILL.md"
    if skill.is_file():
        failures.extend(check_path_refs(root, skill.read_text(encoding="utf-8"), "SKILL.md"))
    task_failures, warnings = check_task_cards(root)
    failures.extend(task_failures)
    return failures, warnings


def main() -> int:
    failures, warnings = run_checks()
    for warning in warnings:
        print(f"WARN: {warning}", file=sys.stderr)
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        print(f"{len(failures)} check(s) failed", file=sys.stderr)
        return 1
    print("agent docs checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
