"""Simulated PR Webhook Runner & Orchestration for Loop 3."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pr_code_reviewer.config import Settings, get_settings
from pr_code_reviewer.verifier.grader import run_verification_loop


def load_fixture_diff(fixture_name: str, *, pr_diffs_dir: Path | None = None) -> str:
    """Load a test PR diff from the fixtures directory with path traversal protection."""
    if "\x00" in fixture_name:
        raise PermissionError(f"Access denied: Invalid fixture name '{fixture_name}'.")

    base_dir = (pr_diffs_dir if pr_diffs_dir is not None else get_settings().pr_diffs_dir).resolve()
    target_path = (base_dir / fixture_name).resolve()
    try:
        target_path.relative_to(base_dir)
    except ValueError as exc:
        raise PermissionError(
            f"Access denied: Path traversal detected in '{fixture_name}'."
        ) from exc

    if not target_path.exists():
        candidate = (base_dir / f"{fixture_name}.diff").resolve()
        try:
            candidate.relative_to(base_dir)
        except ValueError as exc:
            raise PermissionError(
                f"Access denied: Path traversal detected in '{fixture_name}'."
            ) from exc
        target_path = candidate

    if not target_path.is_file():
        raise FileNotFoundError(f"Fixture diff not found: {fixture_name}")
    return target_path.read_text(encoding="utf-8")


def _comment_fingerprint(comment: dict[str, Any]) -> tuple[str, str, str]:
    """Build a semantic identity key for a review comment across PR revisions."""
    return (
        str(comment.get("file_path", "")),
        str(comment.get("issue_type", "")),
        str(comment.get("quote", "")).strip(),
    )


def compute_version_diff(run_v1: dict[str, Any], run_v2: dict[str, Any]) -> dict[str, Any]:
    """Compute semantic difference in review findings between two sequential PR versions."""
    report1 = run_v1.get("report") or {}
    report2 = run_v2.get("report") or {}
    comments_v1 = {_comment_fingerprint(c): c for c in report1.get("comments", [])}
    comments_v2 = {_comment_fingerprint(c): c for c in report2.get("comments", [])}

    resolved_keys = set(comments_v1.keys()) - set(comments_v2.keys())
    new_keys = set(comments_v2.keys()) - set(comments_v1.keys())
    persisting_keys = set(comments_v1.keys()) & set(comments_v2.keys())

    return {
        "status_before": report1.get("status"),
        "status_after": report2.get("status"),
        "total_issues_before": len(comments_v1),
        "total_issues_after": len(comments_v2),
        "resolved_comments": [comments_v1[k] for k in sorted(resolved_keys)],
        "new_comments": [comments_v2[k] for k in sorted(new_keys)],
        "persisting_comments": [comments_v2[k] for k in sorted(persisting_keys)],
    }


def dispatch_pr_review(
    pr_id: str,
    diff_text: str,
    title: str = "",
    use_live_llm: bool = False,
    *,
    output_runs_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Event-driven review dispatcher triggered by PR events."""
    cfg = settings or get_settings()
    runs_root = (output_runs_dir if output_runs_dir is not None else cfg.output_runs_dir).resolve()

    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    safe_pr_id = re.sub(r"[^a-zA-Z0-9_\-]", "_", pr_id.strip())
    if not safe_pr_id:
        raise ValueError("pr_id must not be empty.")
    pr_runs_dir = (runs_root / safe_pr_id).resolve()
    pr_runs_dir.mkdir(parents=True, exist_ok=True)

    existing_versions: list[int] = []
    for run_file_path in pr_runs_dir.glob("run_v*.json"):
        match = re.fullmatch(r"run_v(\d+)\.json", run_file_path.name)
        if match:
            existing_versions.append(int(match.group(1)))
    version = max(existing_versions, default=0) + 1

    # Unique workspace directory prevents same-second collisions
    workspace_dir = pr_runs_dir / f"workspace_v{version}_{timestamp}_{uuid.uuid4().hex[:6]}"
    workspace_dir.mkdir(parents=True, exist_ok=True)

    report, trace = run_verification_loop(
        workspace_dir=workspace_dir,
        diff_text=diff_text,
        pr_id=pr_id,
        use_live_llm=use_live_llm,
        title=title or f"Pull Request {pr_id}",
        settings=cfg,
    )

    run_record: dict[str, Any] = {
        "pr_id": pr_id,
        "title": title or f"Pull Request {pr_id}",
        "version": version,
        "timestamp": timestamp,
        "status": report.status if report else "FAILED",
        "report": report.model_dump() if report else None,
        "trace": trace,
    }

    run_file = pr_runs_dir / f"run_v{version}.json"
    run_file.write_text(json.dumps(run_record, indent=2), encoding="utf-8")

    if version > 1:
        prev_run_file = pr_runs_dir / f"run_v{version - 1}.json"
        if prev_run_file.is_file():
            prev_run = json.loads(prev_run_file.read_text(encoding="utf-8"))
            diff_record = compute_version_diff(prev_run, run_record)
            (pr_runs_dir / f"diff_v{version - 1}_to_v{version}.json").write_text(
                json.dumps(diff_record, indent=2),
                encoding="utf-8",
            )
            run_record["version_diff"] = diff_record

    return run_record
