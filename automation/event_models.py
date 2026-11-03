"""Event and webhook payload schemas for Loop 3 (Automation / Event Loop)."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class GitHubUser(BaseModel):
    login: str
    id: Optional[int] = None


class GitHubRepo(BaseModel):
    full_name: str
    name: str
    owner: GitHubUser


class GitHubPullRequest(BaseModel):
    number: int
    title: str
    state: str = "open"
    user: GitHubUser
    head_branch: str = "feature/patch"
    base_branch: str = "main"
    diff_url: Optional[str] = None
    body: Optional[str] = ""


class WebhookPayload(BaseModel):
    """Normalized representation of a GitHub pull_request webhook payload."""
    action: Literal["opened", "synchronize", "reopened", "closed"]
    pull_request: GitHubPullRequest
    repository: Optional[GitHubRepo] = None
    sender: Optional[GitHubUser] = None
    raw_payload: Dict[str, Any] = Field(default_factory=dict)
