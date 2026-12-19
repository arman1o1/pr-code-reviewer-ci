"""Static code analysis tools for Loop 1 (diff parsing, AST inspection, symbol resolution)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pr_code_reviewer.tools.ast_inspector_tool import (
    CodeQualityVisitor,
    analyze_python_ast,
    inspect_python_ast,
)
from pr_code_reviewer.tools.git_diff_tool import (
    get_changed_files,
    get_file_hunks,
    parse_unified_diff,
)
from pr_code_reviewer.tools.symbol_resolver_tool import resolve_symbol_in_codebase


def build_langchain_tools(*, workspace_dir: Path | None = None) -> list[Any]:
    """Wrap static analysis functions as LangChain tools for live Deep Agent runs."""
    try:
        from langchain_core.tools import tool
    except ImportError as exc:
        raise ImportError(
            "Live agent tools require optional dependencies. "
            'Install them with: pip install -e ".[live]"'
        ) from exc

    bound_boundary = workspace_dir.resolve() if workspace_dir is not None else None

    def _resolve_symbol(symbol_name: str, root_dir: str = ".", max_matches: int = 15) -> str:
        """Search for the definition and usages of a class or function across Python files."""
        target = root_dir
        if bound_boundary is not None and not Path(root_dir).is_absolute():
            target = str((bound_boundary / root_dir).resolve())
        return resolve_symbol_in_codebase(
            symbol_name=symbol_name,
            root_dir=target,
            boundary_dir=bound_boundary,
            max_matches=max_matches,
        )

    return [
        tool(get_changed_files),
        tool(get_file_hunks),
        tool(inspect_python_ast),
        tool(_resolve_symbol),
    ]


__all__ = [
    "CodeQualityVisitor",
    "analyze_python_ast",
    "build_langchain_tools",
    "get_changed_files",
    "get_file_hunks",
    "inspect_python_ast",
    "parse_unified_diff",
    "resolve_symbol_in_codebase",
]
