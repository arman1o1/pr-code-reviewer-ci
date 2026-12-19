"""Live GitHub REST API adapter for posting reviews and fetching PR diffs."""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from typing import Any

from pr_code_reviewer.config import get_settings

_REPO_FULL_NAME_RE = re.compile(r"[\w.-]+/[\w.-]+")


class GitHubAPIError(RuntimeError):
    """Raised when a GitHub REST API request fails."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class GitHubClient:
    """Client for interacting with GitHub Pull Requests via REST API."""

    def __init__(
        self,
        token: str | None = None,
        *,
        base_url: str = "https://api.github.com",
        timeout: float = 15.0,
    ) -> None:
        self.token = token if token is not None else get_settings().github_token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _headers(self, accept: str = "application/vnd.github.v3+json") -> dict[str, str]:
        headers = {
            "Accept": accept,
            "User-Agent": "pr-code-reviewer-ci",
            "Content-Type": "application/json",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _validate_repo(self, repo_full_name: str) -> None:
        if not _REPO_FULL_NAME_RE.fullmatch(repo_full_name):
            raise GitHubAPIError(f"Invalid GitHub repository name: '{repo_full_name}'")

    def fetch_pr_diff(self, repo_full_name: str, pull_number: int) -> str:
        """Fetch the unified diff of a pull request."""
        self._validate_repo(repo_full_name)
        url = f"{self.base_url}/repos/{repo_full_name}/pulls/{pull_number}"
        req = urllib.request.Request(
            url,
            headers=self._headers(accept="application/vnd.github.v3.diff"),
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return str(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise GitHubAPIError(
                f"GitHub API error fetching PR diff: HTTP {exc.code} - {exc.reason}",
                status_code=exc.code,
            ) from exc
        except (OSError, http.client.HTTPException, UnicodeDecodeError) as exc:
            raise GitHubAPIError(f"Network error fetching PR diff: {exc}") from exc

    def post_pr_review(
        self,
        repo_full_name: str,
        pull_number: int,
        body: str,
        event: str = "COMMENT",
        comments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Submit a completed PR review with optional inline comments."""
        self._validate_repo(repo_full_name)
        url = f"{self.base_url}/repos/{repo_full_name}/pulls/{pull_number}/reviews"
        payload: dict[str, Any] = {
            "body": body,
            "event": event,
            "comments": comments or [],
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=self._headers(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                result: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
                return result
        except urllib.error.HTTPError as exc:
            raw_detail = exc.read() if exc.fp is not None else b""
            detail = raw_detail.decode("utf-8", errors="replace")
            raise GitHubAPIError(
                f"GitHub API error posting PR review: HTTP {exc.code} - {detail}",
                status_code=exc.code,
            ) from exc
        except (
            OSError,
            http.client.HTTPException,
            json.JSONDecodeError,
            UnicodeDecodeError,
        ) as exc:
            raise GitHubAPIError(f"Network error posting PR review: {exc}") from exc
