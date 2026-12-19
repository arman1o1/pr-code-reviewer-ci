"""Event and webhook payload schemas for Loop 3 (Automation / Event Loop)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class GitHubUser(BaseModel):
    login: str
    id: int | None = None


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
    diff_url: str | None = None
    body: str | None = ""


class WebhookPayload(BaseModel):
    """Normalized representation of a GitHub pull_request webhook payload."""

    action: Literal["opened", "synchronize", "reopened", "closed"]
    pull_request: GitHubPullRequest
    repository: GitHubRepo | None = None
    sender: GitHubUser | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)
