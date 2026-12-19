"""Unit tests for Loop 3 automation: runner, version diffs, webhook server, and GitHub client."""

from __future__ import annotations

import hashlib
import hmac
import json
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from pr_code_reviewer.automation import (
    GitHubAPIError,
    GitHubClient,
    compute_version_diff,
    create_app,
    dispatch_pr_review,
    load_fixture_diff,
    verify_github_signature,
)
from pr_code_reviewer.config import Settings, get_settings


def _sign(payload: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def _test_settings(tmp_path: Path, **overrides: object) -> Settings:
    base = get_settings(load_env=False)
    defaults = {
        "project_root": base.project_root,
        "agents_md_path": base.agents_md_path,
        "fixtures_dir": base.fixtures_dir,
        "output_runs_dir": tmp_path / "runs",
        "feedback_store_path": tmp_path / "feedback_store.json",
        "github_token": "",
        "webhook_secret": "test-secret",
        "allow_unsigned_webhooks": False,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_security_path_traversal_blocked() -> None:
    with pytest.raises(PermissionError):
        load_fixture_diff("../../credentials.json")


def test_simulated_pr_event_dispatch_and_semantic_versioning(tmp_path: Path) -> None:
    cfg = _test_settings(tmp_path)
    diff_v1 = load_fixture_diff("01_sql_injection.diff")
    diff_v2 = load_fixture_diff("05_clean_refactor.diff")

    run1 = dispatch_pr_review(
        pr_id="PR-SIM-1",
        diff_text=diff_v1,
        title="Initial SQLi commit",
        use_live_llm=False,
        settings=cfg,
    )
    assert run1["version"] == 1
    assert run1["status"] == "CHANGES_REQUESTED"

    run2 = dispatch_pr_review(
        pr_id="PR-SIM-1",
        diff_text=diff_v2,
        title="Clean fix commit",
        use_live_llm=False,
        settings=cfg,
    )
    assert run2["version"] == 2
    assert run2["status"] == "APPROVED"
    assert len(run2["version_diff"]["resolved_comments"]) == len(run1["report"]["comments"]) >= 1
    assert len(run2["version_diff"]["new_comments"]) == 0
    assert len(run2["version_diff"]["persisting_comments"]) == 0


def test_compute_version_diff_matches_semantically_not_by_id() -> None:
    run1 = {
        "report": {
            "status": "CHANGES_REQUESTED",
            "comments": [
                {
                    "comment_id": "REV-1",
                    "file_path": "a.py",
                    "issue_type": "security_flaw",
                    "quote": "+eval(x)",
                }
            ],
        }
    }
    run2 = {
        "report": {
            "status": "CHANGES_REQUESTED",
            "comments": [
                {
                    "comment_id": "REV-1",
                    "file_path": "b.py",
                    "issue_type": "edge_case",
                    "quote": "+open(f)",
                }
            ],
        }
    }
    diff = compute_version_diff(run1, run2)
    assert len(diff["resolved_comments"]) == 1
    assert len(diff["new_comments"]) == 1
    assert len(diff["persisting_comments"]) == 0


def test_verify_github_signature_fail_closed() -> None:
    body = b'{"action": "opened"}'
    # Empty secret must fail closed unless allow_unsigned=True
    assert verify_github_signature(body, None, "") is False
    assert verify_github_signature(body, None, "", allow_unsigned=True) is True
    # Configured secret rejects missing or forged signatures
    assert verify_github_signature(body, None, "prod-secret") is False
    assert verify_github_signature(body, "invalid_sig", "prod-secret") is False
    assert verify_github_signature(body, _sign(body, "wrong"), "prod-secret") is False
    assert verify_github_signature(body, _sign(body, "prod-secret"), "prod-secret") is True


def test_webhook_server_endpoints(tmp_path: Path) -> None:
    cfg = _test_settings(tmp_path, webhook_secret="s3cr3t")
    app = create_app(settings=cfg)
    client = app.test_client()

    health = client.get("/health")
    assert health.status_code == 200
    assert health.get_json()["webhook_signature_enforced"] is True

    # Unsigned webhook rejected with 401
    payload = {
        "action": "opened",
        "pull_request": {"number": 42, "title": "Fix query"},
        "diff": load_fixture_diff("01_sql_injection.diff"),
    }
    raw = json.dumps(payload).encode("utf-8")
    assert client.post("/webhook", data=raw, content_type="application/json").status_code == 401

    # Properly signed webhook succeeds
    resp = client.post(
        "/webhook",
        data=raw,
        content_type="application/json",
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sign(raw, "s3cr3t"),
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["run"]["status"] == "CHANGES_REQUESTED"

    # /simulate-pr path traversal returns 403, missing returns 404, valid returns 200
    trav = client.post("/simulate-pr", json={"fixture_name": "../../secret.txt"})
    assert trav.status_code == 403
    missing = client.post("/simulate-pr", json={"fixture_name": "does_not_exist.diff"})
    assert missing.status_code == 404
    ok = client.post("/simulate-pr", json={"fixture_name": "05_clean_refactor.diff", "pr_id": "S1"})
    assert ok.status_code == 200
    assert ok.get_json()["run"]["status"] == "APPROVED"

    # /runs lists recorded runs
    runs_resp = client.get("/runs")
    assert runs_resp.status_code == 200
    assert runs_resp.get_json()["total_runs"] == 2


def test_github_client_raises_typed_error_on_http_failure() -> None:
    client = GitHubClient(token="fake-token")
    http_err = urllib.error.HTTPError(
        url="https://api.github.com/repos/o/r/pulls/1",
        code=404,
        msg="Not Found",
        hdrs=MagicMock(),
        fp=None,
    )
    with (
        patch("urllib.request.urlopen", side_effect=http_err),
        pytest.raises(GitHubAPIError) as exc,
    ):
        client.fetch_pr_diff("o/r", 1)
    assert exc.value.status_code == 404


def test_webhook_hardening_edge_cases(tmp_path: Path) -> None:
    body = b'{"action": "opened"}'
    # Whitespace-only secret fails closed; non-ASCII signature returns False instead of TypeError
    assert verify_github_signature(body, None, "   ") is False
    assert verify_github_signature(body, "sha256=\u00e9", "prod-secret") is False

    cfg = _test_settings(tmp_path, webhook_secret="s3cr3t")
    client = create_app(settings=cfg).test_client()

    # Non-ASCII signature returns 401 (not 500)
    non_ascii = client.post(
        "/webhook",
        data=body,
        content_type="application/json",
        headers={"X-Hub-Signature-256": "sha256=caf\u00e9"},
    )
    assert non_ascii.status_code == 401

    # Non-object JSON body and non-integer PR number return 400
    raw_list = b"[1, 2, 3]"
    bad_json = client.post(
        "/webhook",
        data=raw_list,
        content_type="application/json",
        headers={"X-Hub-Signature-256": _sign(raw_list, "s3cr3t")},
    )
    assert bad_json.status_code == 400

    raw_bad_pr = json.dumps({"action": "opened", "pull_request": {"number": "abc"}}).encode("utf-8")
    bad_pr = client.post(
        "/webhook",
        data=raw_bad_pr,
        content_type="application/json",
        headers={"X-Hub-Signature-256": _sign(raw_bad_pr, "s3cr3t")},
    )
    assert bad_pr.status_code == 400

    # GitHubClient rejects invalid repo slugs before making network requests
    gh = GitHubClient(token="fake-token")
    with pytest.raises(GitHubAPIError):
        gh.fetch_pr_diff("owner/repo/extra", 1)

    # Version numbering uses max existing version + 1 even with gaps
    pr_dir = tmp_path / "runs" / "GAP-1"
    pr_dir.mkdir(parents=True)
    (pr_dir / "run_v2.json").write_text('{"pr_id": "GAP-1", "version": 2}', encoding="utf-8")
    res = dispatch_pr_review(
        pr_id="GAP-1",
        diff_text=load_fixture_diff("05_clean_refactor.diff"),
        use_live_llm=False,
        settings=cfg,
    )
    assert res["version"] == 3
