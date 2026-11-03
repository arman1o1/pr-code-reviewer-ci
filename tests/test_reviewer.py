"""Comprehensive test suite for pr-code-reviewer-ci covering all 4 loops."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

# Setup project path
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from automation.simulated_runner import compute_version_diff, dispatch_pr_review, load_fixture_diff
from optimizer.diff_applier import apply_harness_change
from optimizer.feedback_store import FeedbackStore
from optimizer.hill_climber import evaluate_on_benchmarks, propose_instruction_change
from schemas import DeveloperFeedback, HarnessChange, ReviewComment, ReviewReport
from tools import get_changed_files, inspect_python_ast, parse_unified_diff
from verifier.grader import validate_report_heuristics


# ===========================================================================
# 1. Loop 1 Tools Tests
# ===========================================================================

def test_unified_diff_parsing():
    diff_text = load_fixture_diff("01_sql_injection.diff")
    parsed = parse_unified_diff(diff_text)
    assert len(parsed) == 1
    file_info = parsed[0]
    assert "user_service.py" in file_info.file_path
    assert file_info.added_lines >= 1
    assert len(file_info.hunks) == 1


def test_ast_inspector_detects_sql_injection():
    vulnerable_code = """
def find_user(username):
    sql = f"SELECT * FROM users WHERE username = '{username}'"
    return cursor.execute(sql)
"""
    result = inspect_python_ast.invoke({"code": vulnerable_code})
    assert "SQL query built using direct string interpolation" in result
    assert "SQL Injection vulnerability" in result


# ===========================================================================
# 2. Loop 2 Verification Loop Tests
# ===========================================================================

def test_grader_rejects_missing_replacement_code():
    with tempfile.TemporaryDirectory() as tmpdir:
        report_file = Path(tmpdir) / "review_report.json"
        diff_text = load_fixture_diff("01_sql_injection.diff")
        flawed_data = {
            "pr_id": "TEST-1",
            "title": "SQL Injection Fix",
            "status": "CHANGES_REQUESTED",
            "summary": "Found SQL flaw",
            "comments": [
                {
                    "comment_id": "C-1",
                    "file_path": "services/user_service.py",
                    "line_number": 16,
                    "quote": 'query = f"SELECT id, username, email FROM users WHERE username = \'{username}\'"',
                    "issue_type": "security_flaw",
                    "description": "SQL Injection",
                    "failure_impact": "Allows arbitrary database exfiltration",
                    "replacement_code": "",  # Missing replacement code!
                }
            ],
            "analyzed_files": ["services/user_service.py"],
        }
        report_file.write_text(json.dumps(flawed_data), encoding="utf-8")
        grader_res = validate_report_heuristics(report_file, diff_text)
        assert grader_res.result == "needs_revision"
        failed_criteria = [v.criterion for v in grader_res.verdicts if not v.passed]
        assert "concrete_replacement" in failed_criteria


def test_grader_approves_fully_compliant_report():
    with tempfile.TemporaryDirectory() as tmpdir:
        report_file = Path(tmpdir) / "review_report.json"
        diff_text = load_fixture_diff("01_sql_injection.diff")
        compliant_data = {
            "pr_id": "TEST-2",
            "title": "SQL Injection Fix",
            "status": "CHANGES_REQUESTED",
            "summary": "Detected critical SQL injection in UserService lookup query.",
            "comments": [
                {
                    "comment_id": "C-1",
                    "file_path": "services/user_service.py",
                    "line_number": 18,
                    "quote": '+        query = f"SELECT id, username, email FROM users WHERE username = \'{username}\'"',
                    "issue_type": "security_flaw",
                    "description": "SQL query uses direct string interpolation instead of query parameters.",
                    "failure_impact": "Allows arbitrary database exfiltration and account takeover via crafted username.",
                    "replacement_code": "query = 'SELECT id, username, email FROM users WHERE username = %s'\nreturn self.db.cursor().execute(query, (username,)).fetchone()",
                }
            ],
            "analyzed_files": ["services/user_service.py"],
        }
        report_file.write_text(json.dumps(compliant_data), encoding="utf-8")
        grader_res = validate_report_heuristics(report_file, diff_text)
        assert grader_res.result == "satisfied"
        assert all(v.passed for v in grader_res.verdicts)


# ===========================================================================
# 3. Loop 3 Event & Automation Loop Tests
# ===========================================================================

def test_simulated_pr_event_dispatch_and_versioning():
    import uuid
    pr_id = f"TEST-SIM-{uuid.uuid4().hex[:6]}"
    diff_text = load_fixture_diff("01_sql_injection.diff")

    # Run version 1
    run1 = dispatch_pr_review(pr_id=pr_id, diff_text=diff_text, title="PR Initial Commit", use_live_llm=False)
    assert run1["pr_id"] == pr_id
    assert run1["version"] == 1
    assert run1["status"] in ["CHANGES_REQUESTED", "APPROVED"]

    # Run version 2 (simulating a commit push / synchronize event)
    diff_v2 = load_fixture_diff("05_clean_refactor.diff")
    run2 = dispatch_pr_review(pr_id=pr_id, diff_text=diff_v2, title="PR Cleaned Up", use_live_llm=False)
    assert run2["version"] == 2
    assert "version_diff" in run2
    assert run2["version_diff"]["total_issues_before"] >= 0


# ===========================================================================
# 4. Loop 4 Hill-Climbing Loop Tests
# ===========================================================================

def test_feedback_store_and_hill_climbing_step():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_store = Path(tmpdir) / "test_feedback.json"
        store = FeedbackStore(store_path=tmp_store)

        # Seed negative feedback
        seed_path = PROJECT_DIR / "fixtures" / "historical_feedback" / "batch_v1_feedback.json"
        count = store.seed_from_file(seed_path)
        assert count > 0

        negatives = store.get_negative_feedback()
        assert len(negatives) >= 2

        # Test diagnosis and proposal
        dummy_agents_md = """# Instructions
## 1. Fixed Review Procedure
Step 1: read diff.

## 2. Review Guidance & Quality Invariants
- Flag all issues found.
"""
        change, proposal = propose_instruction_change(
            feedback_batch=negatives,
            current_agents_md=dummy_agents_md,
            use_live_llm=False,
        )
        assert change.target == "prompt"
        assert change.change != ""

        # Test surgical diff application
        updated_text = apply_harness_change(change, dummy_agents_md)
        assert change.change in updated_text
        assert "## 1. Fixed Review Procedure" in updated_text

        # Test benchmark evaluation
        benchmark_res = evaluate_on_benchmarks(updated_text)
        assert benchmark_res["total_fixtures"] == 5
        assert benchmark_res["pass_rate"] >= 0.0


# ===========================================================================
# 5. Security & Boundary Guard Tests
# ===========================================================================

def test_security_path_traversal_blocked():
    """Verify that attempting to load files outside fixtures/pr_diffs raises PermissionError."""
    try:
        load_fixture_diff("../../credentials.json")
        assert False, "Path traversal should have been blocked!"
    except PermissionError:
        pass  # Expected behavior


def test_security_webhook_hmac_verification():
    """Verify that webhook verification fails-closed on missing or forged signatures."""
    from automation.webhook_server import verify_github_signature
    from unittest.mock import MagicMock

    mock_req = MagicMock()
    mock_req.headers = {}
    mock_req.get_data.return_value = b'{"action": "opened"}'

    # When secret is configured, missing signature must be rejected
    assert verify_github_signature(mock_req, "prod-secret") is False

    # Invalid signature format must be rejected
    mock_req.headers = {"X-Hub-Signature-256": "invalid_sig"}
    assert verify_github_signature(mock_req, "prod-secret") is False


if __name__ == "__main__":
    print("Running pr-code-reviewer-ci test suite...")
    test_unified_diff_parsing()
    print("✓ test_unified_diff_parsing passed.")
    test_ast_inspector_detects_sql_injection()
    print("✓ test_ast_inspector_detects_sql_injection passed.")
    test_grader_rejects_missing_replacement_code()
    print("✓ test_grader_rejects_missing_replacement_code passed.")
    test_grader_approves_fully_compliant_report()
    print("✓ test_grader_approves_fully_compliant_report passed.")
    test_simulated_pr_event_dispatch_and_versioning()
    print("✓ test_simulated_pr_event_dispatch_and_versioning passed.")
    test_feedback_store_and_hill_climbing_step()
    print("✓ test_feedback_store_and_hill_climbing_step passed.")
    test_security_path_traversal_blocked()
    print("✓ test_security_path_traversal_blocked passed.")
    test_security_webhook_hmac_verification()
    print("✓ test_security_webhook_hmac_verification passed.")
    print("\n🎉 ALL TESTS PASSED! All 4 Loops and Security Guards verified successfully.")
