"""CLI entrypoint and interactive 4-loop demonstration for pr-code-reviewer-ci."""

import argparse
import json
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))

from automation.simulated_runner import dispatch_pr_review, load_fixture_diff
from automation.webhook_server import start_server
from config import AGENTS_MD_PATH, WEBHOOK_PORT
from optimizer.feedback_store import FeedbackStore
from optimizer.hill_climber import run_hill_climbing_step


def print_banner(title: str):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def run_demo_all():
    """Execute an end-to-end demonstration of all four engineering loops."""
    print_banner("AUTONOMOUS GITHUB PR REVIEWER & CI BOT: 4-LOOP DEMONSTRATION")

    # -----------------------------------------------------------------------
    # Loop 1 & 2: Agent Review Loop + Verification Grader
    # -----------------------------------------------------------------------
    print_banner("1. LOOPS 1 & 2: AGENT REVIEW + INDEPENDENT VERIFIER")
    fixture = "01_sql_injection.diff"
    print(f"[Loop 1 & 2] Ingesting PR Diff: '{fixture}'...")
    diff_text = load_fixture_diff(fixture)
    print("Diff Snippet:")
    for line in diff_text.splitlines()[:12]:
        print(f"  {line}")

    print("\n[Loop 1 & 2] Executing Review Agent & Rubric Grader...")
    run_record = dispatch_pr_review(
        pr_id="DEMO-PR-101",
        diff_text=diff_text,
        title="Add User Lookup by Username",
        use_live_llm=False,
    )
    report = run_record.get("report")
    print(f"Review Status: {run_record.get('status')}")
    print(f"Report Summary: {report.get('summary') if report else 'N/A'}")
    if report and report.get("comments"):
        print(f"Actionable Comments Generated: {len(report['comments'])}")
        for idx, c in enumerate(report["comments"], 1):
            print(f"  [{idx}] {c['issue_type'].upper()} in {c['file_path']}:{c['line_number']}")
            print(f"      Defect: {c['description']}")
            print(f"      Production Impact: {c['failure_impact']}")
            print(f"      Drop-in Replacement:\n      {c['replacement_code']}")

    # -----------------------------------------------------------------------
    # Loop 3: Event & Automation Loop (PR State Machine & Version Diffs)
    # -----------------------------------------------------------------------
    print_banner("2. LOOP 3: EVENT-DRIVEN AUTOMATION & VERSIONED AUDIT")
    print("[Loop 3] Simulating Developer Push: Author commits fix, triggering 'synchronize' event...")
    clean_diff = load_fixture_diff("05_clean_refactor.diff")
    run_record_v2 = dispatch_pr_review(
        pr_id="DEMO-PR-101",
        diff_text=clean_diff,
        title="Add User Lookup by Username (Revision 2)",
        use_live_llm=False,
    )
    print(f"Version 1 Status: {run_record.get('status')} -> Version 2 Status: {run_record_v2.get('status')}")
    v_diff = run_record_v2.get("version_diff")
    if v_diff:
        print("What Changed Between Runs:")
        print(f"  - Resolved Defects: {len(v_diff.get('resolved_comments', []))}")
        print(f"  - New Defects: {len(v_diff.get('new_comments', []))}")
        print(f"  - Persisting Defects: {len(v_diff.get('persisting_comments', []))}")

    # -----------------------------------------------------------------------
    # Loop 4: Hill-Climbing Loop (Systemic Optimization from Feedback)
    # -----------------------------------------------------------------------
    print_banner("3. LOOP 4: HILL-CLIMBING META-ANALYST OPTIMIZATION")
    print("[Loop 4] Loading developer reactions & dismissal feedback from historical store...")
    store = FeedbackStore()
    seed_path = PROJECT_DIR / "fixtures" / "historical_feedback" / "batch_v1_feedback.json"
    added = store.seed_from_file(seed_path)
    print(f"Seeded {added} developer feedback items into audit store.")

    print("\n[Loop 4] Executing Hill-Climbing Step...")
    hc_result = run_hill_climbing_step(use_live_llm=False, store=store)
    print(f"Optimization Decision: {hc_result.get('decision')}")
    print(f"Baseline Benchmark Pass Rate:  {hc_result.get('baseline_pass_rate')}%")
    print(f"Candidate Benchmark Pass Rate: {hc_result.get('candidate_pass_rate')}%")
    print(f"Instruction Diff Committed:    {hc_result.get('diff_applied')}")
    print("\nAnalyst Proposal Summary:")
    print(hc_result.get("proposal", "").strip())

    print_banner("DEMONSTRATION COMPLETED SUCCESSFULLY")


def main():
    parser = argparse.ArgumentParser(
        description="Autonomous GitHub PR Reviewer & CI Bot (pr-code-reviewer-ci)"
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
        help=f"Launch Flask webhook server on port {WEBHOOK_PORT}",
    )
    args = parser.parse_args()

    if args.demo_all:
        run_demo_all()
    elif args.review:
        diff_text = load_fixture_diff(args.review)
        record = dispatch_pr_review(pr_id="CLI-REV-1", diff_text=diff_text, use_live_llm=False)
        print(json.dumps(record, indent=2))
    elif args.simulate:
        diff_text = load_fixture_diff("01_sql_injection.diff")
        record = dispatch_pr_review(pr_id=args.simulate, diff_text=diff_text, use_live_llm=False)
        print(json.dumps(record, indent=2))
    elif args.hill_climb:
        res = run_hill_climbing_step(use_live_llm=False)
        print(json.dumps(res, indent=2))
    elif args.server:
        print(f"Starting webhook server on port {WEBHOOK_PORT}...")
        start_server(port=WEBHOOK_PORT)
    else:
        # Default behavior: run demo-all
        run_demo_all()


if __name__ == "__main__":
    main()
