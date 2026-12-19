"""Flask webhook server listening for PR events (Loop 3)."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from flask import Flask, Response, jsonify, request

from pr_code_reviewer.automation.github_client import GitHubAPIError, GitHubClient
from pr_code_reviewer.automation.simulated_runner import dispatch_pr_review, load_fixture_diff
from pr_code_reviewer.config import Settings, get_settings

_STATUS_TO_GITHUB_EVENT = {
    "CHANGES_REQUESTED": "REQUEST_CHANGES",
    "COMMENTED": "COMMENT",
    "APPROVED": "APPROVE",
}


def verify_github_signature(
    payload_bytes: bytes,
    signature: str | None,
    secret: str,
    *,
    allow_unsigned: bool = False,
) -> bool:
    """Verify HMAC SHA-256 webhook signature from GitHub with fail-closed security."""
    if not secret.strip():
        return allow_unsigned

    if not signature or not signature.startswith("sha256="):
        return False

    expected = (
        "sha256=" + hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    )
    return hmac.compare_digest(signature.encode("utf-8"), expected.encode("utf-8"))


def create_app(
    settings: Settings | None = None,
    github_client: GitHubClient | None = None,
) -> Flask:
    """Create and configure the Flask webhook application."""
    cfg = settings or get_settings()
    gh_client = github_client or GitHubClient(token=cfg.github_token)
    flask_app = Flask(__name__)

    @flask_app.route("/health", methods=["GET"])
    def health_check() -> tuple[Response, int]:
        return (
            jsonify(
                {
                    "status": "healthy",
                    "service": "pr-code-reviewer-ci",
                    "live_github_configured": bool(cfg.github_token),
                    "webhook_signature_enforced": bool(cfg.webhook_secret)
                    or not cfg.allow_unsigned_webhooks,
                }
            ),
            200,
        )

    @flask_app.route("/webhook", methods=["POST"])
    def github_webhook() -> tuple[Response, int]:
        signature = request.headers.get("X-Hub-Signature-256")
        if not verify_github_signature(
            request.get_data(),
            signature,
            cfg.webhook_secret,
            allow_unsigned=cfg.allow_unsigned_webhooks,
        ):
            return jsonify({"error": "Invalid or missing GitHub webhook HMAC signature."}), 401

        event_type = request.headers.get("X-GitHub-Event", "pull_request")
        raw_payload = request.get_json(silent=True)
        if raw_payload is None:
            payload: dict[str, Any] = {}
        elif isinstance(raw_payload, dict):
            payload = raw_payload
        else:
            return jsonify({"error": "Webhook payload must be a JSON object"}), 400

        if event_type != "pull_request":
            return jsonify({"message": f"Ignored event: {event_type}"}), 200

        action = payload.get("action")
        pr_data = payload.get("pull_request")
        if not isinstance(pr_data, dict) or not pr_data:
            return jsonify({"error": "Missing pull_request in payload"}), 400

        raw_pr_number = pr_data.get("number")
        if raw_pr_number is None:
            return jsonify({"error": "Missing pull_request.number in payload"}), 400
        if isinstance(raw_pr_number, bool):
            return jsonify({"error": "Invalid pull_request.number in payload"}), 400
        try:
            pr_number = int(raw_pr_number)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid pull_request.number in payload"}), 400

        pr_id = f"PR-{pr_number}"
        title = str(pr_data.get("title") or f"Pull Request #{pr_number}")
        repo_data = payload.get("repository")
        if repo_data is not None and not isinstance(repo_data, dict):
            return jsonify({"error": "Invalid repository field in payload"}), 400
        repo_full_name = str((repo_data or {}).get("full_name") or "")

        if action not in {"opened", "synchronize", "reopened"}:
            return jsonify({"message": f"Action '{action}' does not trigger review."}), 200

        diff_text = ""
        if repo_full_name and cfg.github_token:
            try:
                diff_text = gh_client.fetch_pr_diff(repo_full_name, pr_number)
            except GitHubAPIError as exc:
                return jsonify({"error": str(exc)}), 502
        else:
            diff_text = str(payload.get("diff") or "")

        if not diff_text:
            return jsonify({"error": "Unable to obtain PR diff."}), 400

        run_record = dispatch_pr_review(
            pr_id=pr_id,
            diff_text=diff_text,
            title=title,
            use_live_llm=bool(cfg.github_token),
            settings=cfg,
        )

        if repo_full_name and cfg.github_token and run_record.get("report"):
            report = run_record["report"]
            body = f"### Autonomous PR Review Result: `{report['status']}`\n\n{report['summary']}"
            event_name = _STATUS_TO_GITHUB_EVENT.get(report["status"], "COMMENT")
            inline_comments = [
                {
                    "path": c["file_path"],
                    "line": c["line_number"],
                    "body": (
                        f"**[{c['issue_type']}]** {c['description']}\n\n"
                        f"**Impact:** {c['failure_impact']}\n\n"
                        f"```python\n{c['replacement_code']}\n```"
                    ),
                }
                for c in report.get("comments", [])
            ]
            try:
                gh_client.post_pr_review(
                    repo_full_name=repo_full_name,
                    pull_number=pr_number,
                    body=body,
                    event=event_name,
                    comments=inline_comments,
                )
            except GitHubAPIError as exc:
                return jsonify({"error": str(exc), "run": run_record}), 502

        return jsonify({"status": "review_completed", "run": run_record}), 200

    @flask_app.route("/simulate-pr", methods=["POST"])
    def simulate_pr() -> tuple[Response, int]:
        raw_data = request.get_json(silent=True)
        if raw_data is None:
            data: dict[str, Any] = {}
        elif isinstance(raw_data, dict):
            data = raw_data
        else:
            return jsonify({"error": "Request body must be a JSON object"}), 400
        fixture_name = str(data.get("fixture_name", "01_sql_injection.diff"))
        pr_id = str(data.get("pr_id", "SIM-101"))
        title = str(data.get("title", f"Simulated PR {fixture_name}"))
        use_live_llm = bool(data.get("use_live_llm", False))

        try:
            diff_text = load_fixture_diff(fixture_name, pr_diffs_dir=cfg.pr_diffs_dir)
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 403
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404

        try:
            run_record = dispatch_pr_review(
                pr_id=pr_id,
                diff_text=diff_text,
                title=title,
                use_live_llm=use_live_llm,
                settings=cfg,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"status": "simulated_review_completed", "run": run_record}), 200

    @flask_app.route("/runs", methods=["GET"])
    def list_runs() -> tuple[Response, int]:
        runs: list[dict[str, Any]] = []
        if cfg.output_runs_dir.exists():
            for pr_dir in sorted(cfg.output_runs_dir.iterdir()):
                if not pr_dir.is_dir():
                    continue
                for run_file in sorted(pr_dir.glob("run_v*.json")):
                    try:
                        record = json.loads(run_file.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        continue
                    runs.append(
                        {
                            "pr_id": record.get("pr_id"),
                            "version": record.get("version"),
                            "timestamp": record.get("timestamp"),
                            "status": record.get("status"),
                            "file": run_file.name,
                        }
                    )
        return jsonify({"total_runs": len(runs), "runs": runs}), 200

    return flask_app


def start_server(
    host: str = "127.0.0.1",
    port: int | None = None,
    debug: bool = False,
    settings: Settings | None = None,
) -> None:
    """Start the webhook application server."""
    cfg = settings or get_settings()
    flask_app = create_app(settings=cfg)
    flask_app.run(host=host, port=port if port is not None else cfg.webhook_port, debug=debug)
