"""CLI entrypoint and interactive 4-loop demonstration for pr-code-reviewer-ci."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections.abc import Sequence
from pathlib import Path

from pr_code_reviewer import __version__
from pr_code_reviewer.automation.simulated_runner import dispatch_pr_review, load_fixture_diff
from pr_code_reviewer.automation.webhook_server import start_server
from pr_code_reviewer.config import Settings, get_settings
from pr_code_reviewer.optimizer.feedback_store import FeedbackStore
from pr_code_reviewer.optimizer.hill_climber import run_hill_climbing_step


def print_banner(title: str) -> None:
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def run_demo_all(settings: Settings | None = None) -> None:
    """Execute an end-to-end demonstration of all four engineering loops."""
    cfg = settings or get_settings()
    print_banner("AUTONOMOUS GITHUB PR REVIEWER & CI BOT: 4-LOOP DEMONSTRATION")

    # Loop 1 & 2: Agent Review Loop + Verification Grader
    print_banner("1. LOOPS 1 & 2: AGENT REVIEW + INDEPENDENT VERIFIER")
    fixture = "01_sql_injection.diff"
    print(f"[Loop 1 & 2] Ingesting PR Diff: '{fixture}'...")
    diff_text = load_fixture_diff(fixture, pr_diffs_dir=cfg.pr_diffs_dir)
    print("Diff Snippet:")
    for line in diff_text.splitlines()[:12]:
        print(f"  {line}")

    with tempfile.TemporaryDirectory(prefix="pr_reviewer_demo_") as tmpdir:
        tmp_path = Path(tmpdir)
        demo_runs_dir = tmp_path / "runs"

        print("\n[Loop 1 & 2] Executing Deterministic Reviewer & Rubric Grader...")
        run_record = dispatch_pr_review(
            pr_id="DEMO-PR-101",
            diff_text=diff_text,
            title="Add User Lookup by Username",
            use_live_llm=False,
            output_runs_dir=demo_runs_dir,
            settings=cfg,
        )
        report = run_record.get("report")
        print(f"Review Status: {run_record.get('status')}")
        print(f"Report Summary: {report.get('summary') if report else 'N/A'}")
        if report and report.get("comments"):
            print(f"Actionable Comments Generated: {len(report['comments'])}")
            for idx, comment in enumerate(report["comments"], 1):
                print(
                    f"  [{idx}] {comment['issue_type'].upper()} in "
                    f"{comment['file_path']}:{comment['line_number']}"
                )
                print(f"      Defect: {comment['description']}")
                print(f"      Production Impact: {comment['failure_impact']}")
                print(f"      Drop-in Replacement:\n      {comment['replacement_code']}")

        # Loop 3: Event & Automation Loop (PR State Machine & Version Diffs)
        print_banner("2. LOOP 3: EVENT-DRIVEN AUTOMATION & VERSIONED AUDIT")
        print(
            "[Loop 3] Simulating Developer Push: Author commits fix, triggering "
            "'synchronize' event..."
        )
        clean_diff = load_fixture_diff("05_clean_refactor.diff", pr_diffs_dir=cfg.pr_diffs_dir)
        run_record_v2 = dispatch_pr_review(
            pr_id="DEMO-PR-101",
            diff_text=clean_diff,
            title="Add User Lookup by Username (Revision 2)",
            use_live_llm=False,
            output_runs_dir=demo_runs_dir,
            settings=cfg,
        )
        print(
            f"Version 1 Status: {run_record.get('status')} -> "
            f"Version 2 Status: {run_record_v2.get('status')}"
        )
        v_diff = run_record_v2.get("version_diff")
        if v_diff:
            print("What Changed Between Runs:")
            print(f"  - Resolved Defects:   {len(v_diff.get('resolved_comments', []))}")
            print(f"  - New Defects:        {len(v_diff.get('new_comments', []))}")
            print(f"  - Persisting Defects: {len(v_diff.get('persisting_comments', []))}")

        # Loop 4: Hill-Climbing Loop (isolated copy of AGENTS.md so demo is repeatable)
        print_banner("3. LOOP 4: HILL-CLIMBING META-ANALYST OPTIMIZATION")
        print("[Loop 4] Loading developer reactions & dismissal feedback from historical store...")
        store = FeedbackStore(store_path=tmp_path / "feedback_store.json")
        seed_path = cfg.feedback_dir / "batch_v1_feedback.json"
        added = store.seed_from_file(seed_path)
        print(f"Seeded {added} developer feedback items into audit store.")

        demo_agents_md = tmp_path / "AGENTS.md"
        demo_agents_md.write_text(cfg.agents_md_path.read_text(encoding="utf-8"), encoding="utf-8")

        print("\n[Loop 4] Executing Hill-Climbing Step...")
        hc_result = run_hill_climbing_step(
            use_live_llm=False,
            store=store,
            agents_md_path=demo_agents_md,
            pr_diffs_dir=cfg.pr_diffs_dir,
            settings=cfg,
        )
        print(f"Optimization Decision:         {hc_result.get('decision')}")
        print(f"Baseline Benchmark Pass Rate:  {hc_result.get('baseline_pass_rate')}%")
        print(f"Candidate Benchmark Pass Rate: {hc_result.get('candidate_pass_rate')}%")
        print(f"Instruction Diff Committed:    {hc_result.get('diff_applied')}")
        print("\nAnalyst Proposal Summary:")
        print(str(hc_result.get("proposal", "")).strip())

    print_banner("DEMONSTRATION COMPLETED SUCCESSFULLY")


def build_parser(default_port: int) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-reviewer",
        description="Autonomous GitHub PR Reviewer & CI Bot (pr-code-reviewer-ci)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--demo-all",
        action="store_true",
        help="Run end-to-end interactive demo of all four engineering loops",
    )
    parser.add_argument(
        "--review",
        type=str,
        help="Run review on a fixture diff (e.g. 01_sql_injection.diff)",
    )
    parser.add_argument(
        "--simulate",
        type=str,
        help="Simulate a PR webhook event for a given PR ID",
    )
    parser.add_argument(
        "--hill-climb",
        action="store_true",
        help="Run one Hill-Climbing optimization step across benchmark PRs",
    )
    parser.add_argument(
        "--server",
        action="store_true",
        help=f"Launch Flask webhook server on port {default_port}",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=default_port,
        help="Port for the Flask webhook server (used with --server)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use live LLM agents instead of offline deterministic analysis (requires .[live])",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    cfg = get_settings()
    parser = build_parser(cfg.webhook_port)
    args = parser.parse_args(argv)

    if args.demo_all:
        run_demo_all(settings=cfg)
    elif args.review:
        diff_text = load_fixture_diff(args.review, pr_diffs_dir=cfg.pr_diffs_dir)
        record = dispatch_pr_review(
            pr_id="CLI-REV-1",
            diff_text=diff_text,
            use_live_llm=args.live,
            settings=cfg,
        )
        print(json.dumps(record, indent=2))
    elif args.simulate:
        diff_text = load_fixture_diff("01_sql_injection.diff", pr_diffs_dir=cfg.pr_diffs_dir)
        record = dispatch_pr_review(
            pr_id=args.simulate,
            diff_text=diff_text,
            use_live_llm=args.live,
            settings=cfg,
        )
        print(json.dumps(record, indent=2))
    elif args.hill_climb:
        res = run_hill_climbing_step(use_live_llm=args.live, settings=cfg)
        print(json.dumps(res, indent=2))
    elif args.server:
        print(f"Starting webhook server on 127.0.0.1:{args.port}...")
        start_server(port=args.port, settings=cfg)
    else:
        run_demo_all(settings=cfg)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
