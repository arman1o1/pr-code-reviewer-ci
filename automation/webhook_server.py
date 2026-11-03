"""Flask webhook server listening for PR events (Loop 3)."""

import hashlib
import hmac
import json
from pathlib import Path
from flask import Flask, jsonify, request

from automation.github_client import GitHubClient
from automation.simulated_runner import dispatch_pr_review, load_fixture_diff
from config import GITHUB_TOKEN, OUTPUT_RUNS_DIR, WEBHOOK_PORT, WEBHOOK_SECRET

app = Flask(__name__)
github_client = GitHubClient()


def verify_github_signature(req: request, secret: str) -> bool:
    """Verify HMAC SHA-256 webhook signature from GitHub with fail-closed security."""
    if not secret:
        return True  # Permitted in local simulation without secret configured

    signature = req.headers.get("X-Hub-Signature-256")
    if not signature or not signature.startswith("sha256="):
        # Fail closed: reject request if secret is set but signature is missing/invalid
        return False

    expected = "sha256=" + hmac.new(secret.encode("utf-8"), req.get_data(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)


@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "pr-code-reviewer-ci",
        "live_github_configured": bool(GITHUB_TOKEN),
    })


@app.route("/webhook", methods=["POST"])
def github_webhook():
    """Handle incoming GitHub pull_request webhooks."""
    if not verify_github_signature(request, WEBHOOK_SECRET):
        return jsonify({"error": "Invalid GitHub webhook HMAC signature."}), 401

    event_type = request.headers.get("X-GitHub-Event", "pull_request")
    payload = request.get_json(silent=True) or {}

    if event_type != "pull_request":
        return jsonify({"message": f"Ignored event: {event_type}"}), 200

    action = payload.get("action")
    pr_data = payload.get("pull_request", {})
    if not pr_data:
        return jsonify({"error": "Missing pull_request in payload"}), 400

    pr_number = pr_data.get("number")
    pr_id = f"PR-{pr_number}"
    title = pr_data.get("title", f"Pull Request #{pr_number}")
    repo_full_name = payload.get("repository", {}).get("full_name", "")

    # Only process opened or synchronize (commit pushed) events
    if action not in ["opened", "synchronize", "reopened"]:
        return jsonify({"message": f"Action '{action}' does not trigger review."}), 200

    # Fetch diff
    diff_text = ""
    if repo_full_name and GITHUB_TOKEN:
        diff_text = github_client.fetch_pr_diff(repo_full_name, pr_number)
    else:
        diff_text = payload.get("diff", "")

    if not diff_text:
        return jsonify({"error": "Unable to obtain PR diff."}), 400

    # Dispatch review
    run_record = dispatch_pr_review(
        pr_id=pr_id,
        diff_text=diff_text,
        title=title,
        use_live_llm=bool(GITHUB_TOKEN),
    )

    # Post back to GitHub if live mode enabled
    if repo_full_name and GITHUB_TOKEN and run_record.get("report"):
        report = run_record["report"]
        body = f"### 🤖 Autonomous PR Review Result: `{report['status']}`\n\n{report['summary']}"
        github_client.post_pr_review(
            repo_full_name=repo_full_name,
            pull_number=pr_number,
            body=body,
            event="REQUEST_CHANGES" if report["status"] == "CHANGES_REQUESTED" else "APPROVE",
        )

    return jsonify({"status": "review_completed", "run": run_record}), 200


@app.route("/simulate-pr", methods=["POST"])
def simulate_pr():
    """Simulate a PR review event using a local fixture diff."""
    data = request.get_json(silent=True) or {}
    fixture_name = data.get("fixture_name", "01_sql_injection.diff")
    pr_id = data.get("pr_id", "SIM-101")
    title = data.get("title", f"Simulated PR {fixture_name}")
    use_live_llm = data.get("use_live_llm", False)

    try:
        diff_text = load_fixture_diff(fixture_name)
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404

    run_record = dispatch_pr_review(
        pr_id=pr_id,
        diff_text=diff_text,
        title=title,
        use_live_llm=use_live_llm,
    )
    return jsonify({"status": "simulated_review_completed", "run": run_record}), 200


@app.route("/runs", methods=["GET"])
def list_runs():
    """List all past review runs across pull requests."""
    runs = []
    if OUTPUT_RUNS_DIR.exists():
        for pr_dir in OUTPUT_RUNS_DIR.iterdir():
            if pr_dir.is_dir():
                for run_file in sorted(pr_dir.glob("run_v*.json")):
                    try:
                        record = json.loads(run_file.read_text(encoding="utf-8"))
                        runs.append({
                            "pr_id": record.get("pr_id"),
                            "version": record.get("version"),
                            "timestamp": record.get("timestamp"),
                            "status": record.get("status"),
                            "file": run_file.name,
                        })
                    except Exception:
                        continue
    return jsonify({"total_runs": len(runs), "runs": runs}), 200


def start_server(port: int = WEBHOOK_PORT, debug: bool = False):
    """Start the webhook application server."""
    app.run(host="127.0.0.1", port=port, debug=debug)


if __name__ == "__main__":
    start_server(debug=True)
