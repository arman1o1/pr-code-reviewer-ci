"""Factory function to build the Loop 1 Worker Review Agent."""

from pathlib import Path
from typing import Optional, Union

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain.agents.middleware import ModelCallLimitMiddleware

from config import DEFAULT_MODEL, MODEL_CALL_LIMIT
from tools import (
    get_changed_files,
    get_file_hunks,
    inspect_python_ast,
    resolve_symbol_in_codebase,
)

REVIEWER_SYSTEM_PROMPT = """\
You are an autonomous code review agent.
All your operating procedures, output formats, and quality guidelines are defined in /memories/AGENTS.md.
Follow the fixed review procedure, inspect the diff and AST, and write your findings to /review_report.json.
"""


def build_review_agent(
    workspace_dir: Union[str, Path],
    model: Optional[str] = None,
    run_limit: Optional[int] = None,
):
    """Instantiate a Deep Agent configured with a virtual filesystem and code review tools."""
    target_workspace = Path(workspace_dir).resolve()
    target_workspace.mkdir(parents=True, exist_ok=True)

    backend = FilesystemBackend(root_dir=target_workspace, virtual_mode=True)
    active_model = model or DEFAULT_MODEL
    limit = run_limit or MODEL_CALL_LIMIT

    tools = [
        get_changed_files,
        get_file_hunks,
        inspect_python_ast,
        resolve_symbol_in_codebase,
    ]

    agent = create_deep_agent(
        model=active_model,
        system_prompt=REVIEWER_SYSTEM_PROMPT,
        backend=backend,
        memory="/memories/AGENTS.md",
        tools=tools,
        middleware=[
            ModelCallLimitMiddleware(run_limit=limit),
        ],
    )
    return agent
