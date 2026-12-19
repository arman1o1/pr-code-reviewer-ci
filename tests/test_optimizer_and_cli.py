"""Unit tests for Loop 4 optimizer (feedback store, diff applier, hill climber) and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pr_code_reviewer.cli import main as cli_main
from pr_code_reviewer.config import get_settings
from pr_code_reviewer.optimizer import (
    FeedbackStore,
    apply_harness_change,
    evaluate_on_benchmarks,
    propose_instruction_change,
    run_hill_climbing_step,
)
from pr_code_reviewer.schemas import DeveloperFeedback, HarnessChange


def test_apply_harness_change_respects_subsections_and_idempotency() -> None:
    doc = """# Instructions

## 2. Review Guidance & Quality Invariants

- Rule A.

### 2.1 Edge Cases

- Rule B.

---

## 3. Grader Feedback

- Rule C.
"""
    change = HarnessChange(
        target="prompt",
        issue="Noise",
        recurrence="2 PRs",
        evidence=["quote"],
        section="## 2. Review Guidance & Quality Invariants",
        change="Ignore cosmetic refactors.",
    )
    updated = apply_harness_change(change, doc)
    assert "- Ignore cosmetic refactors." in updated
    # Must appear after ### 2.1 subsection and before ## 3. Grader Feedback
    assert updated.index("### 2.1 Edge Cases") < updated.index("- Ignore cosmetic refactors.")
    assert updated.index("- Ignore cosmetic refactors.") < updated.index("## 3. Grader Feedback")
    # Idempotency: applying a second time produces identical text
    assert apply_harness_change(change, updated) == updated


def test_feedback_store_and_hill_climbing_accepts_then_rejects(tmp_path: Path) -> None:
    cfg = get_settings(load_env=False)
    store = FeedbackStore(store_path=tmp_path / "feedback.json")
    added = store.seed_from_file(cfg.feedback_dir / "batch_v1_feedback.json")
    assert added == 3
    assert len(store.get_negative_feedback()) == 2

    # Deduplication on record_feedback
    store.record_feedback(
        DeveloperFeedback(
            pr_id="PR-80",
            comment_id="REV-80-1",
            reaction="thumbs_down",
            resolution="dismissed",
            developer_note="Updated note",
        )
    )
    assert len(store.get_all()) == 3

    agents_copy = tmp_path / "AGENTS.md"
    agents_copy.write_text(cfg.agents_md_path.read_text(encoding="utf-8"), encoding="utf-8")

    # Baseline without anti-noise rule is 80.0% (4/5); hill-climb accepts -> 100.0% (5/5)
    step1 = run_hill_climbing_step(
        use_live_llm=False,
        store=store,
        agents_md_path=agents_copy,
        pr_diffs_dir=cfg.pr_diffs_dir,
    )
    assert step1["status"] == "completed"
    assert step1["baseline_pass_rate"] == 80.0
    assert step1["candidate_pass_rate"] == 100.0
    assert step1["decision"] == "ACCEPT"
    assert step1["diff_applied"] is True

    # Second run already at 100.0% -> REJECT (no further mutation)
    step2 = run_hill_climbing_step(
        use_live_llm=False,
        store=store,
        agents_md_path=agents_copy,
        pr_diffs_dir=cfg.pr_diffs_dir,
    )
    assert step2["decision"] == "REJECT"
    assert step2["diff_applied"] is False


def test_propose_instruction_change_requires_feedback() -> None:
    with pytest.raises(ValueError):
        propose_instruction_change([], "# AGENTS", use_live_llm=False)


def test_evaluate_on_benchmarks_returns_per_fixture_details() -> None:
    cfg = get_settings(load_env=False)
    res = evaluate_on_benchmarks(
        cfg.agents_md_path.read_text(encoding="utf-8"),
        pr_diffs_dir=cfg.pr_diffs_dir,
    )
    assert res["total_fixtures"] == 5
    assert res["passed_fixtures"] == 4
    assert res["pass_rate"] == 80.0


def test_cli_review_and_demo_all(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("OUTPUT_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("FEEDBACK_STORE_PATH", str(tmp_path / "feedback.json"))

    rc = cli_main(["--review", "01_sql_injection.diff"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "CHANGES_REQUESTED"
    assert payload["report"]["comments"][0]["file_path"] == "services/user_service.py"

    rc_demo = cli_main(["--demo-all"])
    assert rc_demo == 0
    demo_out = capsys.readouterr().out
    assert "Version 1 Status: CHANGES_REQUESTED -> Version 2 Status: APPROVED" in demo_out
    assert "Optimization Decision:         ACCEPT" in demo_out
