"""Simulated PR Webhook Runner & Orchestration for Loop 3."""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import OUTPUT_RUNS_DIR, PR_DIFFS_DIR
from schemas import ReviewReport
from verifier.grader import run_verification_loop


def load_fixture_diff(fixture_name: str) -> str:
    """Load a test PR diff from the fixtures directory with path traversal protection."""
    base_dir = PR_DIFFS_DIR.resolve()
    target_path = (PR_DIFFS_DIR / fixture_name).resolve()
    if not target_path.exists():
        target_path = (PR_DIFFS_DIR / f"{fixture_name}.diff").resolve()

    # Prevent path traversal outside fixtures/pr_diffs
    try:
        target_path.relative_to(base_dir)
    except ValueError:
        raise PermissionError(f"Access denied: Path traversal detected in '{fixture_name}'.")

    if not target_path.is_file():
        raise FileNotFoundError(f"Fixture diff not found: {fixture_name}")
    return target_path.read_text(encoding="utf-8")


def compute_version_diff(run_v1: Dict[str, Any], run_v2: Dict[str, Any]) -> Dict[str, Any]:
    """Compute difference in review findings between two sequential PR versions."""
    report1 = run_v1.get("report") or {}
    report2 = run_v2.get("report") or {}
    comments_v1 = {c["comment_id"]: c for c in report1.get("comments", [])}
    comments_v2 = {c["comment_id"]: c for c in report2.get("comments", [])}

    resolved_ids = set(comments_v1.keys()) - set(comments_v2.keys())
    new_ids = set(comments_v2.keys()) - set(comments_v1.keys())
    persisting_ids = set(comments_v1.keys()) & set(comments_v2.keys())

    return {
        "status_before": run_v1.get("report", {}).get("status"),
        "status_after": run_v2.get("report", {}).get("status"),
        "total_issues_before": len(comments_v1),
        "total_issues_after": len(comments_v2),
        "resolved_comments": [comments_v1[cid] for cid in resolved_ids],
        "new_comments": [comments_v2[cid] for cid in new_ids],
        "persisting_comments": [comments_v2[cid] for cid in persisting_ids],
    }


def dispatch_pr_review(
    pr_id: str,
    diff_text: str,
    title: str = "",
    use_live_llm: bool = False,
) -> Dict[str, Any]:
    """Event-driven review dispatcher triggered by PR events."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_pr_id = re.sub(r"[^a-zA-Z0-9_\-]", "_", pr_id)
    pr_runs_dir = (OUTPUT_RUNS_DIR / safe_pr_id).resolve()
    pr_runs_dir.mkdir(parents=True, exist_ok=True)

    workspace_dir = pr_runs_dir / f"workspace_{timestamp}"
    workspace_dir.mkdir(parents=True, exist_ok=True)

    # Count existing runs to determine version number
    existing_runs = sorted(list(pr_runs_dir.glob("run_v*.json")))
    version = len(existing_runs) + 1

    # Execute verification loop
    report, trace = run_verification_loop(
        workspace_dir=workspace_dir,
        diff_text=diff_text,
        pr_id=pr_id,
        use_live_llm=use_live_llm,
    )

    run_record = {
        "pr_id": pr_id,
        "title": title or f"Pull Request {pr_id}",
        "version": version,
        "timestamp": timestamp,
        "status": report.status if report else "FAILED",
        "report": report.model_dump() if report else None,
        "trace": trace,
    }

    # Save version record
    run_file = pr_runs_dir / f"run_v{version}.json"
    run_file.write_text(json.dumps(run_record, indent=2), encoding="utf-8")

    # If previous version exists, compute and save diff
    diff_record = None
    if version > 1:
        prev_run_file = pr_runs_dir / f"run_v{version - 1}.json"
        prev_run = json.loads(prev_run_file.read_text(encoding="utf-8"))
        diff_record = compute_version_diff(prev_run, run_record)
        (pr_runs_dir / f"diff_v{version-1}_to_v{version}.json").write_text(
            json.dumps(diff_record, indent=2), encoding="utf-8"
        )
        run_record["version_diff"] = diff_record

    return run_record
