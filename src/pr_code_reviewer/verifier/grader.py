"""Independent Grader and Verification Loop execution for Loop 2."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pr_code_reviewer.config import Settings, get_settings
from pr_code_reviewer.schemas import CriterionVerdict, GraderResponse, ReviewReport
from pr_code_reviewer.verifier.offline_analyzer import analyze_diff_offline
from pr_code_reviewer.verifier.rubric import DEFAULT_REVIEW_RUBRIC, GRADER_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

_VALID_ISSUE_TYPES = frozenset(
    {"logic_error", "security_flaw", "edge_case", "performance_bottleneck"}
)


def validate_report_heuristics(report_path: Path, diff_text: str) -> GraderResponse:
    """Deterministic verification fallback checking structural invariants offline."""
    if not report_path.exists():
        return GraderResponse(
            result="needs_revision",
            overall_feedback="Deliverable `/review_report.json` was not created.",
            verdicts=[
                CriterionVerdict(
                    criterion="file_existence",
                    passed=False,
                    gap="The agent must generate `/review_report.json` using write_file.",
                )
            ],
        )

    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
        report = ReviewReport(**data)
    except Exception as exc:
        return GraderResponse(
            result="needs_revision",
            overall_feedback=f"Failed to parse `/review_report.json`: {exc}",
            verdicts=[
                CriterionVerdict(
                    criterion="json_schema",
                    passed=False,
                    gap="Deliverable must be valid JSON matching the ReviewReport schema.",
                )
            ],
        )

    if report.status == "APPROVED" and len(report.comments) == 0:
        return GraderResponse(
            result="satisfied",
            overall_feedback="Clean PR approved with zero comments.",
            verdicts=[
                CriterionVerdict(criterion="verbatim_quote", passed=True, quote="N/A"),
                CriterionVerdict(criterion="concrete_replacement", passed=True, quote="N/A"),
                CriterionVerdict(criterion="failure_impact", passed=True, quote="N/A"),
                CriterionVerdict(criterion="no_nitpicks", passed=True, quote="N/A"),
            ],
        )

    verdicts: list[CriterionVerdict] = []

    # 1. Verbatim quote criterion
    quote_passed = True
    quote_gap = ""
    for comment in report.comments:
        if not comment.quote or comment.quote not in diff_text:
            quote_passed = False
            quote_gap = (
                f"Comment '{comment.comment_id}' quote '{comment.quote}' "
                "does not match any verbatim line in `/pr_diff.diff`."
            )
            break
    verdicts.append(
        CriterionVerdict(
            criterion="verbatim_quote",
            passed=quote_passed,
            quote=report.comments[0].quote if report.comments and quote_passed else "",
            gap=quote_gap,
        )
    )

    # 2. Concrete replacement code
    fix_passed = True
    fix_gap = ""
    for comment in report.comments:
        if not comment.replacement_code or len(comment.replacement_code.strip()) < 10:
            fix_passed = False
            fix_gap = f"Comment '{comment.comment_id}' missing actionable drop-in replacement code."
            break
    verdicts.append(
        CriterionVerdict(
            criterion="concrete_replacement",
            passed=fix_passed,
            quote=report.comments[0].replacement_code if report.comments and fix_passed else "",
            gap=fix_gap,
        )
    )

    # 3. Failure impact
    impact_passed = True
    impact_gap = ""
    for comment in report.comments:
        if not comment.failure_impact or len(comment.failure_impact.strip()) < 15:
            impact_passed = False
            impact_gap = (
                f"Comment '{comment.comment_id}' lacks a concrete production failure impact "
                "explanation."
            )
            break
    verdicts.append(
        CriterionVerdict(
            criterion="failure_impact",
            passed=impact_passed,
            quote=report.comments[0].failure_impact if report.comments and impact_passed else "",
            gap=impact_gap,
        )
    )

    # 4. No cosmetic nitpicks
    no_nitpick_passed = True
    nitpick_gap = ""
    for comment in report.comments:
        if comment.issue_type not in _VALID_ISSUE_TYPES:
            no_nitpick_passed = False
            nitpick_gap = (
                f"Comment '{comment.comment_id}' has invalid issue type: '{comment.issue_type}'."
            )
            break
    verdicts.append(
        CriterionVerdict(
            criterion="no_nitpicks",
            passed=no_nitpick_passed,
            quote="All comments classified as high-priority defects",
            gap=nitpick_gap,
        )
    )

    all_passed = all(v.passed for v in verdicts)
    return GraderResponse(
        result="satisfied" if all_passed else "needs_revision",
        verdicts=verdicts,
        overall_feedback=(
            "All rubric criteria met." if all_passed else "One or more rubric criteria failed."
        ),
    )


def grade_review(
    workspace_dir: Path,
    diff_text: str,
    model_name: str | None = None,
    use_heuristics_fallback: bool = True,
    settings: Settings | None = None,
) -> GraderResponse:
    """Evaluate review quality against the rubric using an independent model with heuristic fallback."""
    report_path = workspace_dir / "review_report.json"
    if not report_path.exists():
        return validate_report_heuristics(report_path, diff_text)

    cfg = settings or get_settings()
    try:
        from langchain.chat_models import init_chat_model
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = init_chat_model(model_name or cfg.grader_model, temperature=0.0)
        structured_grader = llm.with_structured_output(GraderResponse)

        deliverable_content = report_path.read_text(encoding="utf-8")
        messages = [
            SystemMessage(content=GRADER_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"<rubric>\n{DEFAULT_REVIEW_RUBRIC}\n</rubric>\n\n"
                    f"<pr_diff>\n{diff_text}\n</pr_diff>\n\n"
                    f"<review_report>\n{deliverable_content}\n</review_report>"
                )
            ),
        ]
        response = structured_grader.invoke(messages)
        if isinstance(response, GraderResponse):
            return response
        return validate_report_heuristics(report_path, diff_text)
    except Exception as exc:
        if use_heuristics_fallback:
            logger.warning("Live grader failed; falling back to heuristics: %s", exc)
            return validate_report_heuristics(report_path, diff_text)
        raise


def run_verification_loop(
    workspace_dir: Path,
    diff_text: str,
    pr_id: str,
    max_iterations: int | None = None,
    use_live_llm: bool = True,
    title: str | None = None,
    settings: Settings | None = None,
) -> tuple[ReviewReport | None, list[dict[str, Any]]]:
    """Execute the full Loop 2 verification loop: draft -> grade -> feedback -> revise -> regrade."""
    cfg = settings or get_settings()
    iterations = max_iterations if max_iterations is not None else cfg.max_rubric_iterations

    workspace = Path(workspace_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)

    memories_dir = workspace / "memories"
    memories_dir.mkdir(parents=True, exist_ok=True)
    if cfg.agents_md_path.is_file():
        (memories_dir / "AGENTS.md").write_text(
            cfg.agents_md_path.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    (workspace / "pr_diff.diff").write_text(diff_text, encoding="utf-8")

    trace_history: list[dict[str, Any]] = []
    final_report: ReviewReport | None = None

    if not use_live_llm:
        report = analyze_diff_offline(pr_id=pr_id, diff_text=diff_text, title=title)
        report_file = workspace / "review_report.json"
        report_file.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        grader_res = validate_report_heuristics(report_file, diff_text)
        trace_history.append({"iteration": 1, "grader_response": grader_res.model_dump()})
        return report, trace_history

    from langchain_core.messages import HumanMessage

    from pr_code_reviewer.agent.review_agent import build_review_agent

    agent = build_review_agent(workspace, settings=cfg)
    messages: list[Any] = [
        HumanMessage(
            content=(
                f"Please review pull request {pr_id}. The full unified diff is in `/pr_diff.diff`. "
                "Follow the review procedure in `/memories/AGENTS.md` and write your deliverable "
                "to `/review_report.json`."
            )
        )
    ]

    for iteration in range(1, iterations + 1):
        agent_result = agent.invoke({"messages": messages})
        grader_res = grade_review(workspace, diff_text, settings=cfg)
        trace_history.append(
            {
                "iteration": iteration,
                "grader_response": grader_res.model_dump(),
            }
        )

        if grader_res.result == "satisfied":
            report_file = workspace / "review_report.json"
            if report_file.exists():
                final_report = ReviewReport(**json.loads(report_file.read_text(encoding="utf-8")))
            break

        gaps = [f"- {v.criterion}: {v.gap}" for v in grader_res.verdicts if not v.passed]
        feedback_prompt = (
            f"Your `/review_report.json` was graded as '{grader_res.result}'. "
            "The following criteria failed:\n"
            + "\n".join(gaps)
            + "\n\nPlease revise `/review_report.json` to address each gap directly and ensure "
            "all criteria pass."
        )
        if isinstance(agent_result, dict) and "messages" in agent_result:
            messages = [*agent_result["messages"], HumanMessage(content=feedback_prompt)]
        else:
            messages.append(HumanMessage(content=feedback_prompt))

    return final_report, trace_history
