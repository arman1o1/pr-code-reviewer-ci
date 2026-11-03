# Implementation Plan: pr-code-reviewer-ci (Autonomous GitHub PR Reviewer & CI Bot) [COMPLETED]

## 1. Goal & Scope

Build a production-grade, 4-loop autonomous code review assistant scoped strictly inside [`Projects/pr-code-reviewer-ci/`](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci):
1. **Loop 1 (Agent Loop)**: Worker agent inspecting git diffs and ASTs to draft high-signal inline reviews. [COMPLETED & VERIFIED]
2. **Loop 2 (Verification Loop)**: Independent Grader testing drafted reviews against a strict 3-criterion rubric (line quote, concrete replacement code block, failure impact). [COMPLETED & VERIFIED]
3. **Loop 3 (Automation Loop)**: Dual-mode webhook runner (simulated offline runner + optional live GitHub adapter) triggering reviews upon PR events. [COMPLETED & VERIFIED]
4. **Loop 4 (Hill-Climbing Loop)**: Meta-analyst optimizing `AGENTS.md` review guidelines based on developer feedback traces across benchmark PRs. [COMPLETED & VERIFIED]

---

## 2. Key Decisions (from `grill-decisions.md`)

- **Integration Mode**: Dual-mode (Local simulated runner with deterministic fixtures + optional live GitHub adapter) ([`grill-decisions.md`](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/grill-decisions.md#L7)).
- **Review Scope**: Logic bugs, security flaws, and unhandled production edge cases; strictly skips formatting/style nitpicks.
- **Analysis Engine**: Fast, deterministic static analysis suite (`git diff` hunk parser + Python `ast` inspector + symbol reference resolver).
- **Verification Strictness**: Strict 3-part rubric requiring verbatim quotes, executable replacement code blocks, and concrete production failure scenarios.
- **Feedback Mechanism**: Dual-source store (local JSON feedback audit logs with webhook reaction sync).
- **Optimization Target**: Surgical prompt diffs to `AGENTS.md` instructions validated against benchmark regression PRs.

---

## 3. Architecture & Interfaces

```mermaid
flowchart TD
    subgraph Loop3 [Loop 3: Event & Automation Loop]
        WH[Webhook Server / Simulated Runner] -->|PR Opened / Pushed| ORCH[Review Orchestrator]
    end

    subgraph Loop1 [Loop 1: Agent Loop]
        ORCH --> RA[Worker Review Agent<br/>create_deep_agent]
        T1[Git Diff Tool] --> RA
        T2[AST Inspector Tool] --> RA
        T3[Symbol Resolver Tool] --> RA
        MEM[AGENTS.md Memory] --> RA
        RA -->|Drafted Inline Comments| DRAFT[/draft_reviews.json/]
    end

    subgraph Loop2 [Loop 2: Verification Loop]
        DRAFT --> GR[Independent Rubric Grader]
        RUB[Rubric: Line Quote + Code Fix + Failure Impact] --> GR
        GR -->|Needs Revision with Gaps| RA
        GR -->|Satisfied| PUB[GitHub API / Local Report Store]
    end

    subgraph Loop4 [Loop 4: Hill-Climbing Loop]
        PUB --> DEV[Developer Feedback: Accept/Reject/Thumbs]
        DEV --> FB[(data/feedback_store.json)]
        FB --> HC[Meta-Analyst Optimizer<br/>gpt-5.5]
        HC -->|Surgical Instruction Diff| AP[Diff Applier]
        AP -->|Evaluate on Benchmark PRs| BENCH[5 Benchmark PR Diffs]
        BENCH -->|Accepted if Pass Rate Improves| MEM
    end
```

---

## 4. Proposed Changes & Milestones

All files are created exclusively inside [`Projects/pr-code-reviewer-ci/`](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci):

### Milestone 1: Project Setup, Schemas & Tooling
- `[NEW]` [config.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/config.py): Runtime constants, model configurations (`DEFAULT_MODEL = "openai:gpt-5.4-mini"`, `ANALYST_MODEL = "openai:gpt-5.5"`), turn limits, and paths.
- `[NEW]` [schemas.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/schemas.py): Pydantic models for Pull Requests, Diff Hunks, Review Comments, Rubric Verdicts, and Harness Changes.
- `[NEW]` [tools/git_diff_tool.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/tools/git_diff_tool.py): Custom tool to parse unified git diffs, map old/new line numbers, and extract changed function scopes.
- `[NEW]` [tools/ast_inspector_tool.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/tools/ast_inspector_tool.py): Custom tool parsing modified Python files via `ast` to detect syntax errors, unhandled exceptions, and dangerous calls (`eval`, unparameterized queries).
- `[NEW]` [tools/symbol_resolver_tool.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/tools/symbol_resolver_tool.py): Resolves imported functions and classes across the repository.

### Milestone 2: Loop 1 & Loop 2 — Worker Agent & Verification Grader
- `[NEW]` [agent/memories/AGENTS.md](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/agent/memories/AGENTS.md): Procedure guidance, review format, and non-pedantic review policy.
- `[NEW]` [agent/review_agent.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/agent/review_agent.py): Deep Agent factory with `FilesystemBackend` and `ModelCallLimitMiddleware`.
- `[NEW]` [verifier/rubric.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/verifier/rubric.py): 3-criterion verification rubric (Line quote, Concrete replacement code, Failure impact) and grader instructions.
- `[NEW]` [verifier/grader.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/verifier/grader.py): Verification execution loop managing review comment grading and gap injection (`MAX_RUBRIC_ITERATIONS = 3`).

### Milestone 3: Loop 3 — Event-Driven Orchestration & Dual-Mode Webhooks
- `[NEW]` [automation/simulated_runner.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/automation/simulated_runner.py): Offline event dispatcher executing reviews against test fixtures and recording versioned audit runs.
- `[NEW]` [automation/github_client.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/automation/github_client.py): Optional live adapter reading PR diffs from GitHub REST API and publishing verified inline review comments.
- `[NEW]` [automation/webhook_server.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/automation/webhook_server.py): Lightweight webhook endpoint listening for PR events (`pull_request.opened`, `synchronize`).

### Milestone 4: Loop 4 — Developer Feedback Capture & Hill-Climbing Loop
- `[NEW]` [optimizer/feedback_store.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/optimizer/feedback_store.py): Audit store tracking developer accept/dismiss signals and thumbs up/down reactions.
- `[NEW]` [optimizer/hill_climber.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/optimizer/hill_climber.py): Meta-analyst agent inspecting batches of dismissed comments, diagnosing root-cause instruction ambiguities, and generating structured `HarnessChange` proposals.
- `[NEW]` [optimizer/diff_applier.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/optimizer/diff_applier.py): Deterministic text diff engine inserting targeted changes into `AGENTS.md`.

### Milestone 5: Benchmark PR Corpus, Test Suite & Interactive CLI
- `[NEW]` [fixtures/pr_diffs/](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/fixtures/pr_diffs): 5 curated benchmark PR diffs:
  - `01_sql_injection.diff`: Raw string concatenation in DB query.
  - `02_race_condition.diff`: Unsynchronized shared mutable state.
  - `03_unhandled_none.diff`: Missing None check leading to production `AttributeError`.
  - `04_resource_leak.diff`: Unclosed database connection / file handle.
  - `05_clean_refactor.diff`: Pure refactoring without bugs (evaluates false positive suppression).
- `[NEW]` [tests/test_reviewer.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/tests/test_reviewer.py): Automated test suite verifying tool parsing, grader rubric enforcement, webhook triggering, and hill-climbing diff proposals.
- `[NEW]` [main.py](file:///c:/Users/admin/Downloads/Coursera/Deeplearning.ai/Loop%20Engineering%20with%20LangChain%20Deep%20Agents/Projects/pr-code-reviewer-ci/main.py): CLI interface to run individual reviews, simulate webhook events, or trigger the hill-climbing optimization loop.

---

## 5. Verification Plan

### Automated Tests
1. **Tooling Verification**: Test `git_diff_tool` and `ast_inspector_tool` accurately extract lines, AST nodes, and flags from test diffs.
2. **Verification Loop Test**: Assert that the Grader rejects a deliberately vague comment (missing code replacement) and approves a complete comment with line quotes and concrete fixes.
3. **Event Loop Test**: Simulate a PR opened webhook event, asserting that the review orchestrator finishes, saves versioned output, and does not alter source files.
4. **Hill-Climbing Step Test**: Run the meta-analyst on seeded negative developer feedback, verify it proposes an instruction change, applies the diff, and measures benchmark pass rate improvement.

### Manual Verification
- Run `python main.py --demo-loop1-2` to inspect a live PR review and its verification trace.
- Run `python main.py --demo-loop3` to simulate an asynchronous webhook trigger.
- Run `python main.py --demo-loop4` to run the hill-climber and display the before/after comparison table.
