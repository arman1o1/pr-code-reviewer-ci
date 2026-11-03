"""Automation and event loop module for pr-code-reviewer-ci."""

from .github_client import GitHubClient
from .simulated_runner import dispatch_pr_review, load_fixture_diff, compute_version_diff
from .webhook_server import app, start_server

__all__ = [
    "GitHubClient",
    "dispatch_pr_review",
    "load_fixture_diff",
    "compute_version_diff",
    "app",
    "start_server",
]
