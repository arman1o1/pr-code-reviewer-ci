"""Deterministic text diff engine for surgical AGENTS.md instruction modifications."""

from __future__ import annotations

import re

from pr_code_reviewer.schemas import HarnessChange


def apply_harness_change(change: HarnessChange, original_text: str) -> str:
    """Insert a proposed surgical instruction change into the specified markdown section.

    - Finds the exact heading specified in `change.section`
    - Respects heading levels so subsections (`###`) remain inside their parent (`##`)
    - Appends the new guideline cleanly before the next same-or-higher-level section
    - Idempotent: returns `original_text` unchanged if the rule is already present
    """
    if change.target != "prompt" or not change.section:
        return original_text

    clean_change = change.change.strip()
    if not clean_change or clean_change in original_text:
        return original_text

    section_name = change.section.strip()
    header_clean = re.sub(r"^#+\s*", "", section_name).strip()
    pattern = re.compile(rf"^(#+)\s+{re.escape(header_clean)}.*$", re.MULTILINE | re.IGNORECASE)

    match = pattern.search(original_text)
    if not match:
        return original_text.rstrip() + f"\n\n### {header_clean}\n\n- {clean_change}\n"

    heading_level = len(match.group(1))
    header_end = match.end()

    # Stop only at a heading of the same or higher level (1..heading_level)
    next_header_pattern = re.compile(rf"^#{{1,{heading_level}}}\s+.*$", re.MULTILINE)
    next_match = next_header_pattern.search(original_text, pos=header_end)

    insertion_line = f"- {clean_change}\n"

    if next_match:
        insert_pos = next_match.start()
        prefix = original_text[:insert_pos].rstrip()
        suffix = original_text[insert_pos:]
        # Keep horizontal rules attached to the following section boundary if present
        if prefix.endswith("---"):
            prefix_without_hr = prefix[:-3].rstrip()
            return f"{prefix_without_hr}\n{insertion_line}\n---\n\n{suffix}"
        return f"{prefix}\n{insertion_line}\n{suffix}"

    return f"{original_text.rstrip()}\n{insertion_line}"
