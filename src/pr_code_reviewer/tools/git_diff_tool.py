"""Unified Git Diff parser and inspector tools."""

from __future__ import annotations

import re

from pr_code_reviewer.schemas import DiffHunk, ParsedDiff

_GIT_DIFF_RE = re.compile(r"^diff --git a/(.*?) b/(.*)$")
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_unified_diff(diff_text: str) -> list[ParsedDiff]:
    """Parse standard git unified diff output into structured ParsedDiff objects."""
    files: list[ParsedDiff] = []
    current_file: ParsedDiff | None = None
    current_hunk: DiffHunk | None = None

    for line in diff_text.splitlines():
        git_match = _GIT_DIFF_RE.match(line)
        if git_match:
            file_path = git_match.group(2)
            current_file = ParsedDiff(file_path=file_path)
            files.append(current_file)
            current_hunk = None
            continue

        if line.startswith("new file mode "):
            if current_file is not None:
                current_file.is_new_file = True
            continue

        if line.startswith("deleted file mode "):
            if current_file is not None:
                current_file.is_deleted_file = True
            continue

        if line == "--- /dev/null":
            if current_file is not None:
                current_file.is_new_file = True
            continue

        if line == "+++ /dev/null":
            if current_file is not None:
                current_file.is_deleted_file = True
            continue

        if current_file is None:
            new_file_match = re.match(r"^\+\+\+ b/(.*)$", line)
            if new_file_match:
                current_file = ParsedDiff(file_path=new_file_match.group(1))
                files.append(current_file)
                current_hunk = None
            continue

        hunk_match = _HUNK_RE.match(line)
        if hunk_match:
            old_start = int(hunk_match.group(1))
            old_lines = int(hunk_match.group(2) or 1)
            new_start = int(hunk_match.group(3))
            new_lines = int(hunk_match.group(4) or 1)
            current_hunk = DiffHunk(
                old_start=old_start,
                old_lines=old_lines,
                new_start=new_start,
                new_lines=new_lines,
                lines=[],
            )
            current_file.hunks.append(current_hunk)
            continue

        if current_hunk is not None:
            if line.startswith("+") and not line.startswith("+++"):
                current_file.added_lines += 1
                current_hunk.lines.append(line)
            elif line.startswith("-") and not line.startswith("---"):
                current_file.deleted_lines += 1
                current_hunk.lines.append(line)
            elif line.startswith(" ") or line == "":
                current_hunk.lines.append(line)

    return files


def get_changed_files(diff_text: str) -> str:
    """Extract list of modified file paths and line change statistics from a unified git diff."""
    parsed = parse_unified_diff(diff_text)
    if not parsed:
        return "No files detected in diff."

    summary: list[str] = []
    for item in parsed:
        flags: list[str] = []
        if item.is_new_file:
            flags.append("new")
        if item.is_deleted_file:
            flags.append("deleted")
        tag = f" ({', '.join(flags)})" if flags else ""
        summary.append(
            f"- `{item.file_path}`{tag}: +{item.added_lines} / -{item.deleted_lines} "
            f"lines across {len(item.hunks)} hunk(s)"
        )
    return "\n".join(summary)


def get_file_hunks(diff_text: str, file_path: str) -> str:
    """Inspect all diff hunks for a specific file with exact line numbers."""
    parsed = parse_unified_diff(diff_text)
    normalized = file_path.strip().lstrip("./")

    # Prefer exact path match, then path-boundary suffix match (e.g., basename)
    target = next((f for f in parsed if f.file_path == normalized), None)
    if target is None:
        target = next(
            (f for f in parsed if f.file_path.endswith(f"/{normalized}")),
            None,
        )
    if target is None:
        return f"File '{file_path}' not found in the diff."

    out = [f"### Diff for {target.file_path}"]
    for idx, hunk in enumerate(target.hunks, 1):
        end_line = hunk.new_start + max(hunk.new_lines - 1, 0)
        out.append(f"\nHunk #{idx} (New lines: {hunk.new_start} to {end_line}):")
        current_new_line = hunk.new_start
        for line in hunk.lines:
            if line.startswith("+"):
                out.append(f"{current_new_line:4d} | {line}")
                current_new_line += 1
            elif line.startswith("-"):
                out.append(f"     | {line}")
            else:
                out.append(f"{current_new_line:4d} | {line}")
                current_new_line += 1
    return "\n".join(out)
