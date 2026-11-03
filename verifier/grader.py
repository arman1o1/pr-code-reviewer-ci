"""Independent Grader and Verification Loop execution for Loop 2."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import HumanMessage, SystemMessage

from config import AGENTS_MD_PATH, GRADER_MODEL, MAX_RUBRIC_ITERATIONS
from schemas import CriterionVerdict, GraderResponse, ReviewReport
from verifier.rubric import DEFAULT_REVIEW_RUBRIC, GRADER_SYSTEM_PROMPT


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
    except Exception as e:
        return GraderResponse(
            result="needs_revision",
            overall_feedback=f"Failed to parse `/review_report.json`: {e}",
            verdicts=[
                CriterionVerdict(
                    criterion="json_schema",
                    passed=False,
                    gap="Deliverable must be valid JSON matching the ReviewReport schema.",
                )
            ],
        )

    verdicts: List[CriterionVerdict] = []

    # If APPROVED with 0 comments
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

    # 1. Verbatim quote criterion
    quote_passed = True
    quote_gap = ""
    for c in report.comments:
        if not c.quote or c.quote not in diff_text:
            quote_passed = False
            quote_gap = f"Comment '{c.comment_id}' quote '{c.quote}' does not match any verbatim line in `/pr_diff.diff`."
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
    for c in report.comments:
        if not c.replacement_code or len(c.replacement_code.strip()) < 10:
            fix_passed = False
            fix_gap = f"Comment '{c.comment_id}' missing actionable drop-in replacement code."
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
    for c in report.comments:
        if not c.failure_impact or len(c.failure_impact.strip()) < 15:
            impact_passed = False
            impact_gap = f"Comment '{c.comment_id}' lacks a concrete production failure impact explanation."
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
    for c in report.comments:
        if c.issue_type not in ["logic_error", "security_flaw", "edge_case", "performance_bottleneck"]:
            no_nitpick_passed = False
            nitpick_gap = f"Comment '{c.comment_id}' has invalid issue type: '{c.issue_type}'."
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
    result = "satisfied" if all_passed else "needs_revision"
    summary = "All rubric criteria met." if all_passed else "One or more rubric criteria failed."

    return GraderResponse(result=result, verdicts=verdicts, overall_feedback=summary)


def grade_review(
    workspace_dir: Path,
    diff_text: str,
    model_name: Optional[str] = None,
    use_heuristics_fallback: bool = True,
) -> GraderResponse:
    """Evaluate review quality against the rubric using an independent model with heuristic fallback."""
    report_path = workspace_dir / "review_report.json"
    if not report_path.exists():
        return validate_report_heuristics(report_path, diff_text)

    try:
        from langchain_openai import ChatOpenAI
        llm = ChatOpenAI(
            model=model_name or GRADER_MODEL,
            temperature=0.0,
        )
        structured_grader = llm.with_structured_output(GraderResponse)

        deliverable_content = report_path.read_text(encoding="utf-8")
        messages = [
            SystemMessage(content=GRADER_SYSTEM_PROMPT),
            HumanMessage(
                content=f"<rubric>\n{DEFAULT_REVIEW_RUBRIC}\n</rubric>\n\n"
                f"<pr_diff>\n{diff_text}\n</pr_diff>\n\n"
                f"<review_report>\n{deliverable_content}\n</review_report>"
            ),
        ]
        response = structured_grader.invoke(messages)
        if isinstance(response, GraderResponse):
            return response
        return validate_report_heuristics(report_path, diff_text)
    except Exception:
        if use_heuristics_fallback:
            return validate_report_heuristics(report_path, diff_text)
        raise


def run_verification_loop(
    workspace_dir: Path,
    diff_text: str,
    pr_id: str,
    max_iterations: int = MAX_RUBRIC_ITERATIONS,
    use_live_llm: bool = True,
) -> Tuple[Optional[ReviewReport], List[Dict[str, Any]]]:
    """Execute the full Loop 2 verification loop: draft -> grade -> feedback -> revise -> regrade."""
    workspace = Path(workspace_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)

    # Initialize workspace memory and incoming diff
    memories_dir = workspace / "memories"
    memories_dir.mkdir(parents=True, exist_ok=True)
    (memories_dir / "AGENTS.md").write_text(AGENTS_MD_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    (workspace / "pr_diff.diff").write_text(diff_text, encoding="utf-8")

    trace_history: List[Dict[str, Any]] = []
    final_report: Optional[ReviewReport] = None

    if not use_live_llm:
        # Offline mode: generate initial heuristic report and grade it
        report_data = {
            "pr_id": pr_id,
            "title": f"Review for {pr_id}",
            "status": "CHANGES_REQUESTED",
            "summary": "Detected potential security vulnerabilities in modified hunks.",
            "comments": [
                {
                    "comment_id": "REV-1",
                    "file_path": "app.py",
                    "line_number": 3,
                    "quote": diff_text.splitlines()[-1] if diff_text.splitlines() else "pass",
                    "issue_type": "security_flaw",
                    "description": "SQL query built with unparameterized input.",
                    "failure_impact": "Direct SQL injection vulnerability allowing unauthorized data manipulation.",
                    "replacement_code": "cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))",
                }
            ],
            "analyzed_files": ["app.py"],
        }
        report_file = workspace / "review_report.json"
        report_file.write_text(json.dumps(report_data, indent=2), encoding="utf-8")
        grader_res = validate_report_heuristics(report_file, diff_text)
        trace_history.append({"iteration": 1, "grader_response": grader_res.model_dump()})
        return ReviewReport(**report_data), trace_history

    # Live Loop
    from agent.review_agent import build_review_agent
    agent = build_review_agent(workspace)
    messages = [
        HumanMessage(
            content=f"Please review pull request {pr_id}. The full unified diff is in `/pr_diff.diff`. "
            "Follow the review procedure in `/memories/AGENTS.md` and write your deliverable to `/review_report.json`."
        )
    ]

    for iteration in range(1, max_iterations + 1):
        # 1. Run agent
        agent_result = agent.invoke({"messages": messages})

        # 2. Grade deliverable
        grader_res = grade_review(workspace, diff_text)
        trace_history.append({
            "iteration": iteration,
            "grader_response": grader_res.model_dump(),
        })

        if grader_res.result == "satisfied":
            report_file = workspace / "review_report.json"
            if report_file.exists():
                final_report = ReviewReport(**json.loads(report_file.read_text(encoding="utf-8")))
            break

        # 3. Inject feedback for revision if failed
        gaps = [f"- {v.criterion}: {v.gap}" for v in grader_res.verdicts if not v.passed]
        feedback_prompt = (
            f"Your `/review_report.json` was graded as '{grader_res.result}'. The following criteria failed:\n"
            + "\n".join(gaps)
            + "\n\nPlease revise `/review_report.json` to address each gap directly and ensure all criteria pass."
        )
        if isinstance(agent_result, dict) and "messages" in agent_result:
            messages = list(agent_result["messages"]) + [HumanMessage(content=feedback_prompt)]
        else:
            messages.append(HumanMessage(content=feedback_prompt))

    return final_report, trace_history
