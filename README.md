# Autonomous GitHub PR Reviewer and CI Bot

[![CI](https://github.com/arman1o1/pr-code-reviewer-ci/actions/workflows/ci.yml/badge.svg)](https://github.com/arman1o1/pr-code-reviewer-ci/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**`pr-code-reviewer-ci`** is an automated pull request code review system and CI bot with deterministic offline AST/diff analysis, rubric-verified review generation, a fail-closed GitHub webhook server, and feedback-driven prompt hill-climbing.

The system implements four engineering loops:

1. **Loop 1 – Static & Agent Review**: Parses unified git diffs, runs Python AST security/logic checks (SQL injection, `eval`/`exec`, unclosed `open()`, mutable default arguments on sync/async functions, bare `except:`), detects diff regressions (removed locks and `None` guards), and optionally invokes a LangChain Deep Agent in a sandboxed virtual filesystem.
2. **Loop 2 – Verification Grader**: Independently validates `/review_report.json` against a 4-part rubric (`verbatim_quote`, `concrete_replacement`, `failure_impact`, `no_nitpicks`) with bounded revision cycles.
3. **Loop 3 – Event-Driven Automation**: Flask webhook server with fail-closed `X-Hub-Signature-256` HMAC-SHA256 verification, GitHub REST API integration, and semantic version diffing across PR commits.
4. **Loop 4 – Hill-Climbing Optimizer**: Diagnoses recurring developer dismissals from the feedback store, applies surgical section-aware updates to `AGENTS.md`, and commits changes only when benchmark pass rate improves.

## Project Structure

```text
pr-code-reviewer-ci/
├── .github/workflows/ci.yml         # Ruff, Mypy, Pytest, and CLI smoke tests
├── pyproject.toml                   # PEP 621 package manifest & tool config
├── .env.example                     # Environment variable template
├── LICENSE                          # MIT License
├── src/pr_code_reviewer/
│   ├── config.py                    # Immutable Settings loader (no import-time side effects)
│   ├── schemas.py                   # Pydantic v2 models across all 4 loops
│   ├── cli.py                       # `pr-reviewer` CLI entrypoint
│   ├── tools/
│   │   ├── git_diff_tool.py         # Unified diff parser and hunk inspector
│   │   ├── ast_inspector_tool.py    # Python AST security & logic visitor
│   │   └── symbol_resolver_tool.py  # Boundary-confined cross-file symbol resolver
│   ├── agent/
│   │   ├── review_agent.py          # Lazy-imported Deep Agent factory (optional .[live])
│   │   └── memories/AGENTS.md       # Procedural review guidelines & quality invariants
│   ├── verifier/
│   │   ├── offline_analyzer.py      # Deterministic AST + diff-regression PR analyzer
│   │   ├── rubric.py                # 4-criterion verification rubric & grader prompt
│   │   └── grader.py                # Heuristic & LLM verification loop orchestrator
│   ├── automation/
│   │   ├── event_models.py          # GitHub webhook event schemas
│   │   ├── github_client.py         # Timeout-guarded GitHub REST API client
│   │   ├── simulated_runner.py      # Path-safe fixture loader & versioned PR dispatcher
│   │   └── webhook_server.py        # Hardened Flask webhook app factory
│   └── optimizer/
│       ├── feedback_store.py        # Persistent JSON store for developer reactions
│       ├── diff_applier.py          # Heading-level-aware surgical markdown patcher
│       └── hill_climber.py          # Benchmark-gated instruction optimizer
├── fixtures/
│   ├── pr_diffs/                    # 5 benchmark diffs (SQLi, race, None, leak, clean)
│   └── historical_feedback/         # Seeded developer dismissal/acceptance logs
└── tests/                           # Isolated offline CPU pytest suite
```

## Setup

### Prerequisites
- Python 3.11 or higher

### Installation

```bash
git clone https://github.com/arman1o1/pr-code-reviewer-ci.git
cd pr-code-reviewer-ci

# Core offline engine, CLI, webhook server, and dev tools
python -m venv .venv
source .venv/bin/activate        # On Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Optional: install LangChain / Deep Agents for live LLM review & grading
pip install -e ".[live]"
```

Configure optional credentials for live GitHub/LLM execution:

```bash
cp .env.example .env
```

## Usage

### 1. Run the 4-Loop Offline Demonstration
```bash
pr-reviewer --demo-all
```
Runs Loops 1–4 end-to-end in an isolated temporary workspace: catches SQL injection in `01_sql_injection.diff`, verifies resolution on `05_clean_refactor.diff`, and runs a hill-climbing step improving benchmark pass rate from `80.0%` to `100.0%`.

### 2. Review a Specific Fixture Diff
```bash
pr-reviewer --review 01_sql_injection.diff
```

### 3. Run a Hill-Climbing Optimization Step
```bash
pr-reviewer --hill-climb
```

### 4. Start the Webhook Server
```bash
export WEBHOOK_SECRET="your-secret"
pr-reviewer --server --port 5055
```
By default, `/webhook` fails closed (`401`) if `WEBHOOK_SECRET` is unset. For local unsigned webhook testing only, explicitly set `ALLOW_UNSIGNED_WEBHOOKS=1`.

## Development & Testing

```bash
ruff check src tests
ruff format --check src tests
mypy src
pytest -v
```

## Security Architecture

- **Fail-Closed HMAC Verification**: `/webhook` enforces `X-Hub-Signature-256` SHA-256 validation via `hmac.compare_digest` and rejects unsigned requests unless `ALLOW_UNSIGNED_WEBHOOKS=1` is explicitly enabled.
- **Canonical Path Traversal Guards**: Both `load_fixture_diff` (returning `403` via `/simulate-pr`) and `resolve_symbol_in_codebase` enforce canonical `Path.relative_to()` boundary checks.
- **Sandboxed Live Agent Execution**: Deep Agent file operations are confined to a virtual workspace root (`FilesystemBackend(virtual_mode=True)`).
- **Prompt Injection Defense**: The verification grader treats all pull request diffs and transcript content as untrusted observations, evaluating only against `<rubric>`.
