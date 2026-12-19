"""Factory function to build the Loop 1 Worker Review Agent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pr_code_reviewer.config import Settings, get_settings
from pr_code_reviewer.tools import build_langchain_tools

REVIEWER_SYSTEM_PROMPT = """\
You are an autonomous code review agent.
All your operating procedures, output formats, and quality guidelines are defined in /memories/AGENTS.md.
Follow the fixed review procedure, inspect the diff and AST, and write your findings to /review_report.json.
"""


def build_review_agent(
    workspace_dir: str | Path,
    model: str | None = None,
    run_limit: int | None = None,
    settings: Settings | None = None,
) -> Any:
    """Instantiate a Deep Agent configured with a virtual filesystem and code review tools."""
    try:
        from deepagents import create_deep_agent
        from deepagents.backends import FilesystemBackend
        from langchain.agents.middleware import ModelCallLimitMiddleware
    except ImportError as exc:
        raise ImportError(
            "Live Deep Agent execution requires optional dependencies. "
            'Install them with: pip install -e ".[live]"'
        ) from exc

    cfg = settings or get_settings()
    target_workspace = Path(workspace_dir).resolve()
    target_workspace.mkdir(parents=True, exist_ok=True)

    backend = FilesystemBackend(root_dir=target_workspace, virtual_mode=True)
    active_model = model or cfg.reviewer_model
    limit = run_limit if run_limit is not None else cfg.model_call_limit

    return create_deep_agent(
        model=active_model,
        system_prompt=REVIEWER_SYSTEM_PROMPT,
        backend=backend,
        memory=["/memories/AGENTS.md"],
        tools=build_langchain_tools(workspace_dir=target_workspace),
        middleware=[
            ModelCallLimitMiddleware(run_limit=limit),
        ],
    )
