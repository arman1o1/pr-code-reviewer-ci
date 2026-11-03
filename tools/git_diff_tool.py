"""Unified Git Diff parser and inspector tools for Deep Agents."""

import re
from typing import List, Optional
from langchain.tools import tool
from schemas import DiffHunk, ParsedDiff


def parse_unified_diff(diff_text: str) -> List[ParsedDiff]:
    """Parse standard git unified diff output into structured ParsedDiff objects."""
    files: List[ParsedDiff] = []
    current_file: Optional[ParsedDiff] = None
    current_hunk: Optional[DiffHunk] = None

    diff_lines = diff_text.splitlines()
    for line in diff_lines:
        # Match git diff header: diff --git a/path b/path
        git_match = re.match(r"^diff --git a/(.*?) b/(.*)$", line)
        if git_match:
            file_path = git_match.group(2)
            current_file = ParsedDiff(file_path=file_path)
            files.append(current_file)
            current_hunk = None
            continue

        if current_file is None:
            # Fallback for diffs starting with +++ b/path
            new_file_match = re.match(r"^\+\+\+ b/(.*)$", line)
            if new_file_match:
                current_file = ParsedDiff(file_path=new_file_match.group(1))
                files.append(current_file)
                current_hunk = None
            continue

        # Match hunk header: @@ -10,5 +10,8 @@
        hunk_match = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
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


@tool
def get_changed_files(diff_text: str) -> str:
    """Extract list of modified file paths and line change statistics from a unified git diff."""
    parsed = parse_unified_diff(diff_text)
    if not parsed:
        return "No files detected in diff."
    
    summary = []
    for f in parsed:
        summary.append(
            f"- `{f.file_path}`: +{f.added_lines} / -{f.deleted_lines} lines across {len(f.hunks)} hunk(s)"
        )
    return "\n".join(summary)


@tool
def get_file_hunks(diff_text: str, file_path: str) -> str:
    """Inspect all diff hunks for a specific file with exact line numbers."""
    parsed = parse_unified_diff(diff_text)
    target = next((f for f in parsed if f.file_path == file_path or file_path in f.file_path), None)
    if not target:
        return f"File '{file_path}' not found in the diff."

    out = [f"### Diff for {target.file_path}"]
    for idx, h in enumerate(target.hunks, 1):
        out.append(f"\nHunk #{idx} (New lines: {h.new_start} to {h.new_start + h.new_lines - 1}):")
        current_new_line = h.new_start
        for line in h.lines:
            if line.startswith("+"):
                out.append(f"{current_new_line:4d} | {line}")
                current_new_line += 1
            elif line.startswith("-"):
                out.append(f"     | {line}")
            else:
                out.append(f"{current_new_line:4d} | {line}")
                current_new_line += 1
    return "\n".join(out)
