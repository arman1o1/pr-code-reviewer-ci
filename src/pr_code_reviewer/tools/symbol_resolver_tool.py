"""Cross-file symbol and import resolver tool with canonical root confinement."""

from __future__ import annotations

import os
import re
from pathlib import Path

_IGNORED_DIRS = frozenset({".git", "__pycache__", ".venv", "venv", ".agents", "node_modules"})


def resolve_symbol_in_codebase(
    symbol_name: str,
    root_dir: str = ".",
    *,
    boundary_dir: Path | None = None,
    max_matches: int = 15,
) -> str:
    """Search for the definition and usages of a class or function across Python files in root_dir."""
    boundary = (boundary_dir if boundary_dir is not None else Path.cwd()).resolve()
    base_path = Path(root_dir).resolve()

    try:
        base_path.relative_to(boundary)
    except ValueError as exc:
        raise PermissionError(
            f"Access denied: root_dir '{root_dir}' escapes allowed boundary '{boundary}'."
        ) from exc

    if not base_path.exists():
        return f"Directory '{root_dir}' does not exist."

    def_pattern = re.compile(
        rf"^\s*(?:async\s+def|def|class)\s+{re.escape(symbol_name)}\b",
        re.MULTILINE,
    )
    usage_pattern = re.compile(rf"\b{re.escape(symbol_name)}\b")

    matches: list[str] = []
    for root, dirs, files in os.walk(base_path):
        dirs[:] = sorted(d for d in dirs if d not in _IGNORED_DIRS)
        for filename in sorted(files):
            if not filename.endswith(".py"):
                continue
            file_path = (Path(root) / filename).resolve()
            try:
                rel_path = file_path.relative_to(boundary).as_posix()
            except ValueError:
                continue
            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            for line_no, line in enumerate(content.splitlines(), 1):
                if def_pattern.match(line):
                    matches.append(f"DEFINITION in `{rel_path}:{line_no}` -> `{line.strip()}`")
                elif usage_pattern.search(line) and len(matches) < max_matches:
                    matches.append(f"USAGE in `{rel_path}:{line_no}` -> `{line.strip()}`")

    if not matches:
        return f"Symbol '{symbol_name}' not found in Python files under {root_dir}."

    return "\n".join(matches)
