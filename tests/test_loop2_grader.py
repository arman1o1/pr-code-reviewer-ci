"""Unit tests for Loop 2 deterministic offline analyzer and rubric grader."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pr_code_reviewer.automation.simulated_runner import load_fixture_diff
from pr_code_reviewer.verifier import (
    analyze_diff_offline,
    run_verification_loop,
    validate_report_heuristics,
)


@pytest.mark.parametrize(
    ("fixture_name", "expected_file", "expected_issue_type"),
    [
        ("01_sql_injection.diff", "services/user_service.py", "security_flaw"),
        ("02_race_condition.diff", "cache/session_cache.py", "edge_case"),
        ("03_unhandled_none.diff", "handlers/payment_handler.py", "edge_case"),
        ("04_resource_leak.diff", "reports/exporter.py", "edge_case"),
    ],
)
def test_offline_analyzer_catches_defect_fixtures_and_passes_rubric(
    tmp_path: Path,
    fixture_name: str,
    expected_file: str,
    expected_issue_type: str,
) -> None:
    diff_text = load_fixture_diff(fixture_name)
    report, trace = run_verification_loop(
        workspace_dir=tmp_path,
        diff_text=diff_text,
        pr_id=f"TEST-{fixture_name}",
        use_live_llm=False,
    )
    assert report is not None
    assert report.status == "CHANGES_REQUESTED"
    assert len(report.comments) >= 1
    assert report.comments[0].file_path == expected_file
    assert report.comments[0].issue_type == expected_issue_type
    assert trace[0]["grader_response"]["result"] == "satisfied"


def test_offline_analyzer_approves_clean_refactor(tmp_path: Path) -> None:
    diff_text = load_fixture_diff("05_clean_refactor.diff")
    report = analyze_diff_offline(pr_id="CLEAN-1", diff_text=diff_text)
    assert report.status == "APPROVED"
    assert report.comments == []

    report_file = tmp_path / "review_report.json"
    report_file.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    grader_res = validate_report_heuristics(report_file, diff_text)
    assert grader_res.result == "satisfied"


def test_grader_rejects_missing_replacement_code(tmp_path: Path) -> None:
    report_file = tmp_path / "review_report.json"
    diff_text = load_fixture_diff("04_resource_leak.diff")
    added_line = next(
        line for line in diff_text.splitlines() if line.startswith("+") and "open(" in line
    )
    flawed_data = {
        "pr_id": "TEST-1",
        "title": "Resource Leak Fix",
        "status": "CHANGES_REQUESTED",
        "summary": "Found unclosed file handle",
        "comments": [
            {
                "comment_id": "C-1",
                "file_path": "reports/exporter.py",
                "line_number": 10,
                "quote": added_line,
                "issue_type": "edge_case",
                "description": "File opened without context manager",
                "failure_impact": "File descriptor leak under repeated requests or exceptions",
                "replacement_code": "",
            }
        ],
        "analyzed_files": ["reports/exporter.py"],
    }
    report_file.write_text(json.dumps(flawed_data), encoding="utf-8")
    grader_res = validate_report_heuristics(report_file, diff_text)
    assert grader_res.result == "needs_revision"
    failed_criteria = [v.criterion for v in grader_res.verdicts if not v.passed]
    assert "concrete_replacement" in failed_criteria


def test_grader_rejects_missing_file_and_bad_quote(tmp_path: Path) -> None:
    diff_text = load_fixture_diff("04_resource_leak.diff")
    missing_res = validate_report_heuristics(tmp_path / "missing.json", diff_text)
    assert missing_res.result == "needs_revision"
    assert missing_res.verdicts[0].criterion == "file_existence"

    bad_quote_file = tmp_path / "review_report.json"
    bad_quote_file.write_text(
        json.dumps(
            {
                "pr_id": "TEST-Q",
                "title": "Bad Quote",
                "status": "CHANGES_REQUESTED",
                "summary": "Bad quote test",
                "comments": [
                    {
                        "comment_id": "C-1",
                        "file_path": "reports/exporter.py",
                        "line_number": 10,
                        "quote": "this line is fabricated",
                        "issue_type": "edge_case",
                        "description": "Unclosed file",
                        "failure_impact": "File descriptor leak under repeated calls",
                        "replacement_code": 'with open(file_path, "w", encoding="utf-8") as f:',
                    }
                ],
                "analyzed_files": ["reports/exporter.py"],
            }
        ),
        encoding="utf-8",
    )
    bad_res = validate_report_heuristics(bad_quote_file, diff_text)
    assert bad_res.result == "needs_revision"
    failed = [v.criterion for v in bad_res.verdicts if not v.passed]
    assert "verbatim_quote" in failed
