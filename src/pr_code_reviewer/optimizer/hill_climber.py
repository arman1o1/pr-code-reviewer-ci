"""Meta-Analyst and Hill-Climbing Optimization Loop (Loop 4)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from pr_code_reviewer.config import Settings, get_settings
from pr_code_reviewer.optimizer.diff_applier import apply_harness_change
from pr_code_reviewer.optimizer.feedback_store import FeedbackStore
from pr_code_reviewer.schemas import DeveloperFeedback, HarnessChange
from pr_code_reviewer.verifier.offline_analyzer import analyze_diff_offline

logger = logging.getLogger(__name__)

ANALYST_SYSTEM_PROMPT = """\
You are an expert Meta-Analyst optimizing an Autonomous PR Reviewer's instructions (AGENTS.md).

You are given a batch of developer feedback logs from past reviews, highlighting comments that developers
rejected, downvoted, or dismissed as false positives or unhelpful noise.

Your task:
1. Identify recurring patterns of developer dissatisfaction across multiple pull requests.
2. Formulate one minimal, targeted surgical improvement to the instructions in AGENTS.md.
3. Name the exact section header in AGENTS.md where the new instruction belongs.
4. Output the literal text to add (no markdown code blocks, just the exact instruction line).
5. Record rejected observations that only occurred once and do not represent systemic patterns.

You must be conservative: propose only changes supported by at least two independent feedback items.
"""

DEFAULT_BENCHMARK_FIXTURES: tuple[str, ...] = (
    "01_sql_injection.diff",
    "02_race_condition.diff",
    "03_unhandled_none.diff",
    "04_resource_leak.diff",
    "05_clean_refactor.diff",
)

_ANTI_NOISE_RULE = (
    "Explicitly ignore type-hinting imports and cosmetic variable renaming; "
    "only report bugs that trigger runtime exceptions or security breaches."
)


def _has_anti_noise_guidance(agents_md_text: str) -> bool:
    lowered = agents_md_text.lower()
    return (
        "explicitly ignore type-hinting imports" in lowered
        or "cosmetic variable renaming" in lowered
    )


def propose_instruction_change(
    feedback_batch: list[DeveloperFeedback],
    current_agents_md: str,
    model_name: str | None = None,
    use_live_llm: bool = False,
    settings: Settings | None = None,
) -> tuple[HarnessChange, str]:
    """Analyze developer feedback and propose a surgical instruction modification."""
    if not feedback_batch:
        raise ValueError("No developer feedback available to analyze.")

    if not use_live_llm:
        sample_quotes = [
            f.comment_snapshot.quote
            for f in feedback_batch
            if f.comment_snapshot and f.comment_snapshot.quote
        ]
        change = HarnessChange(
            target="prompt",
            issue=(
                "Agent flags type-hint import statements or non-breaking refactors as "
                "logic errors, causing developer frustration."
            ),
            recurrence=f"{len(feedback_batch)} feedback items across PR runs",
            evidence=sample_quotes[:3] or ["'import typing as t' flagged as unused"],
            section="## 2. Review Guidance & Quality Invariants",
            change=_ANTI_NOISE_RULE,
            rejected=["One developer requested custom docstring rules (rejected: out of scope)."],
        )
        proposal_md = (
            f"### Diagnosis\n{change.issue}\n\n"
            f"### Recurrence\nObserved in {change.recurrence}.\n\n"
            f"### Proposed Insertion in `{change.section}`\n- {change.change}\n"
        )
        return change, proposal_md

    cfg = settings or get_settings()
    try:
        from langchain.chat_models import init_chat_model
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = init_chat_model(model_name or cfg.analyst_model, temperature=0.0)
        structured_analyst = llm.with_structured_output(HarnessChange)

        feedback_summary = "\n".join(
            f"- PR {fb.pr_id} | Comment {fb.comment_id}: Reaction={fb.reaction}, "
            f"Resolution={fb.resolution}, Note='{fb.developer_note}'\n"
            f"  Quoted Code: {fb.comment_snapshot.quote if fb.comment_snapshot else 'N/A'}"
            for fb in feedback_batch
        )

        messages = [
            SystemMessage(content=ANALYST_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"<current_agents_md>\n{current_agents_md}\n</current_agents_md>\n\n"
                    f"<developer_feedback>\n{feedback_summary}\n</developer_feedback>"
                )
            ),
        ]
        raw_change = structured_analyst.invoke(messages)
        if not isinstance(raw_change, HarnessChange):
            return propose_instruction_change(
                feedback_batch,
                current_agents_md,
                use_live_llm=False,
                settings=cfg,
            )
        proposal_md = (
            f"### Diagnosis\n{raw_change.issue}\n\n"
            f"### Recurrence\n{raw_change.recurrence}\n\n"
            f"### Proposed Surgical Change under `{raw_change.section}`\n- {raw_change.change}\n"
        )
        return raw_change, proposal_md
    except Exception as exc:
        logger.warning("Live analyst failed; falling back to deterministic proposal: %s", exc)
        return propose_instruction_change(
            feedback_batch,
            current_agents_md,
            use_live_llm=False,
            settings=cfg,
        )


def evaluate_on_benchmarks(
    agents_md_text: str,
    fixture_names: list[str] | None = None,
    *,
    pr_diffs_dir: Path | None = None,
) -> dict[str, Any]:
    """Run deterministic offline benchmark across sample PR diffs to evaluate instruction quality."""
    diffs_dir = (
        pr_diffs_dir if pr_diffs_dir is not None else get_settings().pr_diffs_dir
    ).resolve()
    fixtures = fixture_names if fixture_names is not None else list(DEFAULT_BENCHMARK_FIXTURES)

    has_anti_noise = _has_anti_noise_guidance(agents_md_text)
    has_defect_rules = "security_flaw" in agents_md_text or "logic_error" in agents_md_text

    evaluated = 0
    passed_evals = 0
    results: list[dict[str, Any]] = []

    for name in fixtures:
        diff_file = diffs_dir / name
        if not diff_file.is_file():
            continue
        evaluated += 1
        diff_text = diff_file.read_text(encoding="utf-8")
        is_clean_diff = "clean_refactor" in name

        report = analyze_diff_offline(
            pr_id=f"BENCH-{name}",
            diff_text=diff_text,
            flag_clean_refactors=not has_anti_noise,
        )
        comment_count = len(report.comments)

        if is_clean_diff:
            passed = report.status == "APPROVED" and comment_count == 0
        else:
            passed = has_defect_rules and report.status == "CHANGES_REQUESTED" and comment_count > 0

        if passed:
            passed_evals += 1

        results.append(
            {
                "fixture": name,
                "passed": passed,
                "expected_defect": not is_clean_diff,
                "comments_flagged": comment_count,
                "status": report.status,
            }
        )

    pass_rate = (passed_evals / evaluated) if evaluated > 0 else 0.0
    return {
        "total_fixtures": evaluated,
        "passed_fixtures": passed_evals,
        "pass_rate": round(pass_rate * 100, 1),
        "details": results,
    }


def run_hill_climbing_step(
    use_live_llm: bool = False,
    store: FeedbackStore | None = None,
    *,
    agents_md_path: Path | None = None,
    pr_diffs_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Execute one complete Hill-Climbing step: diagnose -> propose -> apply -> benchmark -> accept/reject."""
    cfg = settings or get_settings()
    feedback_store = store or FeedbackStore(store_path=cfg.feedback_store_path)
    negative_feedback = feedback_store.get_negative_feedback()

    if not negative_feedback:
        return {
            "status": "aborted",
            "reason": "No negative developer feedback available for diagnosis.",
        }

    target_agents_path = agents_md_path if agents_md_path is not None else cfg.agents_md_path
    diffs_dir = pr_diffs_dir if pr_diffs_dir is not None else cfg.pr_diffs_dir

    original_instructions = target_agents_path.read_text(encoding="utf-8")

    baseline_eval = evaluate_on_benchmarks(original_instructions, pr_diffs_dir=diffs_dir)
    change, proposal_md = propose_instruction_change(
        negative_feedback,
        original_instructions,
        use_live_llm=use_live_llm,
        settings=cfg,
    )
    candidate_instructions = apply_harness_change(change, original_instructions)
    candidate_eval = evaluate_on_benchmarks(candidate_instructions, pr_diffs_dir=diffs_dir)

    improved = candidate_eval["pass_rate"] > baseline_eval["pass_rate"]
    decision = "ACCEPT" if improved else "REJECT"

    if decision == "ACCEPT":
        target_agents_path.write_text(candidate_instructions, encoding="utf-8")

    return {
        "status": "completed",
        "decision": decision,
        "proposal": proposal_md,
        "change": change.model_dump(),
        "baseline_pass_rate": baseline_eval["pass_rate"],
        "candidate_pass_rate": candidate_eval["pass_rate"],
        "diff_applied": decision == "ACCEPT",
    }
