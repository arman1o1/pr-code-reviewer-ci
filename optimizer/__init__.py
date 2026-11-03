"""Optimizer and Hill-Climbing loop package (Loop 4)."""

from .diff_applier import apply_harness_change
from .feedback_store import FeedbackStore
from .hill_climber import (
    evaluate_on_benchmarks,
    propose_instruction_change,
    run_hill_climbing_step,
)

__all__ = [
    "apply_harness_change",
    "FeedbackStore",
    "evaluate_on_benchmarks",
    "propose_instruction_change",
    "run_hill_climbing_step",
]
