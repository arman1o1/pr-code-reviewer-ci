"""Cross-file symbol and import resolver tool."""

import os
import re
from pathlib import Path
from langchain.tools import tool


@tool
def resolve_symbol_in_codebase(symbol_name: str, root_dir: str = ".") -> str:
    """Search for the definition and usages of a class or function across Python files in root_dir."""
    matches = []
    base_path = Path(root_dir).resolve()

    # Confine exploration to course workspace to prevent arbitrary filesystem crawl
    workspace_root = Path(__file__).resolve().parent.parent.parent.parent
    try:
        base_path.relative_to(workspace_root)
    except ValueError:
        base_path = Path(__file__).resolve().parent.parent

    def_pattern = re.compile(rf"^\s*(?:async\s+def|def|class)\s+{re.escape(symbol_name)}\b", re.MULTILINE)
    usage_pattern = re.compile(rf"\b{re.escape(symbol_name)}\b")

    for root, _, files in os.walk(base_path):
        if any(ignored in root for ignored in [".git", "__pycache__", ".venv", "venv", ".agents"]):
            continue
        for f in files:
            if not f.endswith(".py"):
                continue
            file_path = Path(root) / f
            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            for line_no, line in enumerate(content.splitlines(), 1):
                if def_pattern.match(line):
                    matches.append(f"DEFINITION in `{file_path.as_posix()}:{line_no}` -> `{line.strip()}`")
                elif usage_pattern.search(line) and not def_pattern.match(line):
                    if len(matches) < 15:  # Cap usages to maintain context economy
                        matches.append(f"USAGE in `{file_path.as_posix()}:{line_no}` -> `{line.strip()}`")

    if not matches:
        return f"Symbol '{symbol_name}' not found in Python files under {root_dir}."

    return "\n".join(matches)
