"""Loop 4 Feedback Store, Surgical Diff Applier, and Hill-Climbing Optimizer."""

from pr_code_reviewer.optimizer.diff_applier import apply_harness_change
from pr_code_reviewer.optimizer.feedback_store import FeedbackStore
from pr_code_reviewer.optimizer.hill_climber import (
    ANALYST_SYSTEM_PROMPT,
    evaluate_on_benchmarks,
    propose_instruction_change,
    run_hill_climbing_step,
)

__all__ = [
    "ANALYST_SYSTEM_PROMPT",
    "FeedbackStore",
    "apply_harness_change",
    "evaluate_on_benchmarks",
    "propose_instruction_change",
    "run_hill_climbing_step",
]
