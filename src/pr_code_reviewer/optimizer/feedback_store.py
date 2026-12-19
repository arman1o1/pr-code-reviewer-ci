"""Local audit and persistence store for developer reactions to review comments."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pr_code_reviewer.config import get_settings
from pr_code_reviewer.schemas import DeveloperFeedback


class FeedbackStore:
    """Manages recording and querying developer reactions to review comments."""

    def __init__(self, store_path: Path | None = None) -> None:
        self.store_path = (
            store_path if store_path is not None else get_settings().feedback_store_path
        )
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.store_path.exists():
            self.store_path.write_text("[]", encoding="utf-8")

    def _read_all(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _write_all(self, records: list[dict[str, Any]]) -> None:
        self.store_path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    def record_feedback(self, feedback: DeveloperFeedback) -> None:
        """Append or replace a developer reaction in the audit store."""
        records = [r for r in self._read_all() if r.get("comment_id") != feedback.comment_id]
        records.append(feedback.model_dump())
        self._write_all(records)

    def get_all(self) -> list[DeveloperFeedback]:
        """Retrieve all recorded feedback."""
        return [DeveloperFeedback(**r) for r in self._read_all()]

    def get_negative_feedback(self) -> list[DeveloperFeedback]:
        """Filter feedback where comments were dismissed or downvoted."""
        return [
            fb
            for fb in self.get_all()
            if fb.reaction == "thumbs_down" or fb.resolution == "dismissed"
        ]

    def seed_from_file(self, json_file: Path) -> int:
        """Seed feedback store from a historical feedback JSON file."""
        if not json_file.is_file():
            return 0
        data = json.loads(json_file.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return 0
        records = self._read_all()
        existing_ids = {r.get("comment_id") for r in records}
        added = 0
        for entry in data:
            if isinstance(entry, dict) and entry.get("comment_id") not in existing_ids:
                records.append(entry)
                existing_ids.add(entry.get("comment_id"))
                added += 1
        self._write_all(records)
        return added
