"""Deterministic text diff engine for surgical AGENTS.md instruction modifications."""

import re
from schemas import HarnessChange


def apply_harness_change(change: HarnessChange, original_text: str) -> str:
    """Insert a proposed surgical instruction change into the specified markdown section.

    Follows the Lesson 6 Hill-Climbing design:
    - Finds the exact heading specified in change.section
    - Appends the new guideline cleanly before the next section
    - Leaves all other sections intact
    """
    if change.target != "prompt" or not change.section:
        return original_text

    # Idempotency check: avoid inserting duplicate rules
    clean_change = change.change.strip()
    if clean_change in original_text:
        return original_text

    section_name = change.section.strip()
    # Normalize markdown header prefix
    header_clean = re.sub(r"^#+\s*", "", section_name).strip()
    pattern = re.compile(rf"^(#+\s+{re.escape(header_clean)}.*)$", re.MULTILINE | re.IGNORECASE)

    match = pattern.search(original_text)
    if not match:
        # If section heading is not found, append to end of document
        return original_text.rstrip() + f"\n\n### {header_clean}\n\n- {change.change.strip()}\n"

    header_start = match.start()
    header_end = match.end()

    # Find the next header at the same or higher level
    next_header_pattern = re.compile(r"^(#{1,3}\s+.*)$", re.MULTILINE)
    next_match = next_header_pattern.search(original_text, pos=header_end)

    insertion_text = f"\n- {change.change.strip()}\n"

    if next_match:
        insert_pos = next_match.start()
        # Insert right before next section
        new_text = (
            original_text[:insert_pos].rstrip()
            + "\n"
            + insertion_text
            + "\n"
            + original_text[insert_pos:]
        )
    else:
        new_text = original_text.rstrip() + "\n" + insertion_text

    return new_text
