"""Loop 3 Event-Driven Automation, GitHub API adapter, and Flask webhook server."""

from pr_code_reviewer.automation.event_models import (
    GitHubPullRequest,
    GitHubRepo,
    GitHubUser,
    WebhookPayload,
)
from pr_code_reviewer.automation.github_client import GitHubAPIError, GitHubClient
from pr_code_reviewer.automation.simulated_runner import (
    compute_version_diff,
    dispatch_pr_review,
    load_fixture_diff,
)
from pr_code_reviewer.automation.webhook_server import (
    create_app,
    start_server,
    verify_github_signature,
)

__all__ = [
    "GitHubAPIError",
    "GitHubClient",
    "GitHubPullRequest",
    "GitHubRepo",
    "GitHubUser",
    "WebhookPayload",
    "compute_version_diff",
    "create_app",
    "dispatch_pr_review",
    "load_fixture_diff",
    "start_server",
    "verify_github_signature",
]
