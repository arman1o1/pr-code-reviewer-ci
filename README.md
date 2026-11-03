# Autonomous GitHub PR Reviewer and CI Bot

Autonomous GitHub PR Reviewer is an automated code review assistant built on LangChain Deep Agents. It intercepts pull requests, performs AST and diff analysis using sandboxed static tools, verifies drafted review comments against strict engineering rubrics before publication, and self-optimizes its review instructions based on developer feedback.

The system implements four engineering loops:
- **Loop 1 (Agent Loop)**: Worker agent performing AST syntax, security vulnerability, and git diff analysis.
- **Loop 2 (Verification Loop)**: Independent grader evaluating comments against a 3-part rubric (verbatim diff quote, drop-in replacement code, failure impact) with bounded revision cycles.
- **Loop 3 (Automation Loop)**: Event-driven webhook handler managing versioned review runs and diff comparisons across commits.
- **Loop 4 (Hill-Climbing Loop)**: Meta-analyst diagnosing recurring developer dismissals and evaluating surgical prompt diffs across benchmark PR suites.

---

## Project Structure

```text
Projects/pr-code-reviewer-ci/
├── config.py                  # Runtime settings, model tiers, and execution limits
├── schemas.py                 # Pydantic data models for PRs, reviews, rubrics, and feedback
├── main.py                    # Unified CLI runner and 4-loop demonstration
├── requirements.txt           # Project dependencies
├── .env.example               # Environment variables template
├── agent/
│   ├── review_agent.py        # Deep Agent factory with virtual filesystem backend
│   └── memories/
│       └── AGENTS.md          # Procedural review guidelines and quality invariants
├── verifier/
│   ├── rubric.py              # Objective 3-criterion verification rubric
│   └── grader.py              # Independent grader and iterative revision orchestrator
├── automation/
│   ├── event_models.py        # Webhook event schemas
│   ├── github_client.py       # GitHub REST API adapter
│   ├── simulated_runner.py    # Offline PR dispatcher with version diffing
│   └── webhook_server.py      # Flask webhook server with HMAC-SHA256 verification
├── optimizer/
│   ├── feedback_store.py      # Local audit persistence for developer reactions
│   ├── diff_applier.py        # Surgical markdown instruction patcher
│   └── hill_climber.py        # Meta-analyst benchmark evaluation engine
├── fixtures/
│   ├── pr_diffs/              # 5 benchmark PR diffs (SQLi, race conditions, leaks, etc.)
│   └── historical_feedback/  # Seeded developer reaction logs
└── tests/
    └── test_reviewer.py       # Automated test suite covering all 4 loops and security guards
```

---

## Setup

### Prerequisites
- Python 3.11 or higher
- Git

### Installation

1. Clone the repository and navigate into the project directory:
   ```bash
   git clone https://github.com/<your-username>/pr-code-reviewer-ci.git
   cd pr-code-reviewer-ci
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate       # On Linux/macOS
   # or: .venv\Scripts\activate    # On Windows
   ```

3. Install project dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` to configure your OpenAI API key and optional GitHub credentials.

---

## Usage

### 1. Interactive 4-Loop Demonstration
Execute an end-to-end demonstration running all four loops sequentially:
```bash
python main.py --demo-all
```

### 2. Review a Specific Diff
Review an individual pull request diff fixture offline:
```bash
python main.py --review 01_sql_injection.diff
```

### 3. Run the Hill-Climbing Optimization Step
Run the meta-analyst against negative feedback to optimize review guidelines:
```bash
python main.py --hill-climb
```

### 4. Start the Webhook Server
Launch the Flask webhook listener to receive GitHub pull request events:
```bash
python main.py --server
```
By default, the server binds to `127.0.0.1:5055` with fail-closed HMAC-SHA256 signature verification enabled when `WEBHOOK_SECRET` is configured.

---

## Testing

Run the automated test suite covering tool parsing, grader rubric enforcement, webhook event dispatching, hill-climbing diff proposals, and security traversal guards:

```bash
python tests/test_reviewer.py
```

Expected output:
```text
Running pr-code-reviewer-ci test suite...
✓ test_unified_diff_parsing passed.
✓ test_ast_inspector_detects_sql_injection passed.
✓ test_grader_rejects_missing_replacement_code passed.
✓ test_grader_approves_fully_compliant_report passed.
✓ test_simulated_pr_event_dispatch_and_versioning passed.
✓ test_feedback_store_and_hill_climbing_step passed.
✓ test_security_path_traversal_blocked passed.
✓ test_security_webhook_hmac_verification passed.

ALL TESTS PASSED! All 4 Loops and Security Guards verified successfully.
```

---

## Security Architecture

- **Fail-Closed HMAC Verification**: Webhook endpoints enforce `X-Hub-Signature-256` SHA-256 validation when a webhook secret is configured.
- **Path Traversal Guards**: Fixture loading and PR run artifact paths are strictly confined to assigned subdirectories using canonical path resolution.
- **Sandboxed Execution**: Deep Agent file access is confined to a virtual workspace root (`FilesystemBackend(virtual_mode=True)`).
- **Prompt Injection Defense**: The verification grader treats all pull request diffs and transcript text as untrusted observations, preventing malicious instructions embedded in code from overriding quality rubrics.
