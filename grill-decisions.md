# Decision Log: pr-code-reviewer-ci (Autonomous GitHub PR Reviewer & CI Bot)

## 1. Decision Tree

| # | Decision | Depends on | Status | Choice | Why |
|---|----------|-----------|--------|--------|-----|
| 1 | GitHub Integration Mode (Live vs. Dual-Mode Mock/Live) | — | resolved | Dual-mode: Local simulated webhook runner + optional live GitHub adapter | Enables offline reproducible development with live GitHub compatibility |
| 2 | Review Scope & Target Vulnerability/Issue Types | 1 | resolved | Logic errors, security flaws, and unhandled edge cases | High-signal focus that ignores formatting nitpicks and targets actionable defects |
| 3 | Tooling & Analysis Engine (AST/Linters vs. Containerized Execution) | 2 | resolved | Static analysis suite: git diff parser + Python AST inspection + symbol resolver | Fast, deterministic, zero-container overhead, safe inside virtual filesystem |
| 4 | Verification Rubric & Grader Enforcement Level | 2 | resolved | Strict 3-criterion rubric: Line quote + Concrete replacement fix + Failure impact explanation | Eliminates hand-waving; forces every review comment to be actionable and verified |
| 5 | Developer Feedback Ingestion Mechanism for Loop 4 | 1 | resolved | Dual-source store: Local JSON feedback store with GitHub reaction/resolution sync | Seamless offline benchmarking with live webhook reaction capture |
| 6 | Hill-Climbing Optimization Target (Instructions vs. Rubric) | 5 | resolved | Target `AGENTS.md` review guidelines | Directly aligns with Lesson 6: surgical instruction diffs verified on test PR batch |
| 7 | Core Agent Harness | — | pre-answered | Deep Agents (`create_deep_agent` + `FilesystemBackend` + `RubricMiddleware`) | Direct course stack from pyproject.toml |
| 8 | Primary Model Tier | 7 | pre-answered | `gpt-5.4-mini` (worker/grader) & `gpt-5.5` (analyst) | Aligns with course efficiency & reasoning split |
| 9 | Target Language Ecosystem to Review | — | pre-answered | Python codebases initially | Fits workspace tooling & AST parsing |

---

## 2. Shared Understanding
- **What is being built**: An automated code review bot operating across four distinct engineering loops:
  - **Loop 1 (Agent Loop)**: Parses unified git diffs, traverses ASTs, inspects codebase context, and drafts inline review comments.
  - **Loop 2 (Verification Loop)**: An independent Grader tests drafted comments against an objective 3-part rubric (verbatim quote, concrete replacement code block, failure impact). Any failing comment undergoes iterative revision before publication.
  - **Loop 3 (Automation Loop)**: Triggered asynchronously by simulated PR webhooks (or live GitHub Webhooks), posting versioned review comments and summaries. The merge gate remains strictly human-controlled.
  - **Loop 4 (Hill-Climbing Loop)**: Collects developer reaction signals (thumbs-up/down, accepted fixes vs. dismissed comments) across historical reviews, uses a meta-analyst model to detect recurring flaws, and evaluates surgical prompt diffs to `AGENTS.md` against a regression test PR suite.
- **For whom**: Software development teams and open-source maintainers who want automated reviews with high signal-to-noise ratio and verifiable code fixes.
- **Explicitly out of scope**: Formatting nitpicks (black/flake8 matters are left to linters), automated direct code merging, and executing untrusted foreign code in root environments.

---

## 3. Assumptions
- The primary target for code analysis is Python codebases (leveraging standard library `ast` and git diff tools).
- The local development environment has access to an `OPENAI_API_KEY` supporting `gpt-5.4-mini` and `gpt-5.5` (or compatible model endpoints).
- When operating in offline simulation mode, the bot reads deterministic PR fixtures stored in `fixtures/pr_diffs/`.

---

## 4. Top Risks & Mitigations
1. **Risk: LLM hallucinating line numbers or phantom syntax errors in complex diffs.**  
   *Mitigation*: The worker agent is equipped with a custom AST parser tool that validates hunk offsets and verifies syntax before submitting drafts to the grader.
2. **Risk: Grader becoming too lenient and approving generic advice without code fixes.**  
   *Mitigation*: Enforce a strict verbatim quote requirement with code block format validation in the grader prompt, identical to Lesson 4.
3. **Risk: Hill-Climbing loop overfitting instruction changes to a single noisy developer reaction.**  
   *Mitigation*: Require evidence from at least two independent PR review traces before the meta-analyst can propose a change, followed by batch evaluation across all benchmark PRs before applying.
