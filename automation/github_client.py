"""Live GitHub REST API adapter for posting reviews and fetching PR diffs."""

import json
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from config import GITHUB_TOKEN


class GitHubClient:
    """Client for interacting with GitHub Pull Requests via REST API."""

    def __init__(self, token: Optional[str] = None):
        self.token = token or GITHUB_TOKEN
        self.base_url = "https://api.github.com"

    def _headers(self, accept: str = "application/vnd.github.v3+json") -> Dict[str, str]:
        headers = {
            "Accept": accept,
            "User-Agent": "pr-code-reviewer-ci",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def fetch_pr_diff(self, repo_full_name: str, pull_number: int) -> str:
        """Fetch the unified diff of a pull request."""
        url = f"{self.base_url}/repos/{repo_full_name}/pulls/{pull_number}"
        req = urllib.request.Request(url, headers=self._headers(accept="application/vnd.github.v3.diff"))
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return f"Error fetching PR diff from GitHub: HTTP {e.code} - {e.reason}"
        except Exception as e:
            return f"Error fetching PR diff from GitHub: {e}"

    def post_pr_review(
        self,
        repo_full_name: str,
        pull_number: int,
        body: str,
        event: str = "COMMENT",
        comments: Optional[list] = None,
    ) -> Dict[str, Any]:
        """Submit a completed PR review with optional inline comments."""
        url = f"{self.base_url}/repos/{repo_full_name}/pulls/{pull_number}/reviews"
        payload = {
            "body": body,
            "event": event,
            "comments": comments or [],
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=self._headers(), method="POST")
        try:
            with urllib.request.urlopen(req) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return {"error": f"HTTP {e.code}: {e.read().decode('utf-8')}"}
        except Exception as e:
            return {"error": str(e)}
