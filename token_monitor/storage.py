"""Persistent state for the side panel."""

from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4


ALLOWED_COLUMNS = ("todo", "doing", "done")
MAX_TASKS = 200
MAX_TASK_TITLE_LENGTH = 500
MAX_TASK_CONTENT_LENGTH = 5_000
MAX_WEEKLY_NOTES = 100
MAX_WEEKLY_NOTE_LENGTH = 1_000


def default_state() -> dict:
    """Return a new empty panel state."""
    return {"tasks": [], "weekly_notes": []}


def default_screen_preference() -> dict:
    """Return an unset display binding."""
    return {"screen_id": None, "screen_name": ""}


class StateStore:
    """Load and atomically save the user's local board state."""

    def __init__(self, path: Path | None = None):
        if path is None:
            path = (
                Path.home()
                / "Library"
                / "Application Support"
                / "TokenMonitor"
                / "state.json"
            )
        self.path = path

    def load(self) -> dict:
        """Load state, falling back to an empty board when unavailable."""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return default_state()
        return self._sanitize(raw)

    def save(self, state: dict) -> dict:
        """Sanitize and atomically persist state."""
        clean = self._sanitize(state)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(".tmp")
        temp_path.write_text(
            json.dumps(clean, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp_path, self.path)
        return clean

    def _sanitize(self, state: object) -> dict:
        if not isinstance(state, dict):
            return default_state()

        weekly_notes = state.get("weekly_notes")
        if not isinstance(weekly_notes, list):
            legacy_note = state.get("weekly_note", "")
            weekly_notes = [legacy_note] if isinstance(legacy_note, str) else []

        clean_weekly_notes = []
        for note in weekly_notes[:MAX_WEEKLY_NOTES]:
            if not isinstance(note, str):
                continue
            note = note.strip()[:MAX_WEEKLY_NOTE_LENGTH]
            if note:
                clean_weekly_notes.append(note)

        tasks = state.get("tasks", [])
        if not isinstance(tasks, list):
            tasks = []

        clean_tasks = []
        column_orders = {column: 0 for column in ALLOWED_COLUMNS}
        for task in tasks[:MAX_TASKS]:
            if not isinstance(task, dict):
                continue

            title = task.get("title", "")
            if not isinstance(title, str):
                continue
            title = title.strip()[:MAX_TASK_TITLE_LENGTH]
            if not title:
                continue

            content = task.get("content", "")
            if not isinstance(content, str):
                content = ""
            content = content.strip()[:MAX_TASK_CONTENT_LENGTH]

            column = task.get("column", "todo")
            if column not in ALLOWED_COLUMNS:
                column = "todo"

            task_id = task.get("id")
            if not isinstance(task_id, str) or not task_id.strip():
                task_id = str(uuid4())

            clean_tasks.append(
                {
                    "id": task_id,
                    "title": title,
                    "content": content,
                    "column": column,
                    "order": column_orders[column],
                }
            )
            column_orders[column] += 1

        return {"tasks": clean_tasks, "weekly_notes": clean_weekly_notes}


class ScreenPreferenceStore:
    """Persist the single display that owns the edge panel."""

    def __init__(self, path: Path | None = None):
        if path is None:
            path = (
                Path.home()
                / "Library"
                / "Application Support"
                / "TokenMonitor"
                / "preferences.json"
            )
        self.path = path

    def load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return default_screen_preference()
        return self._sanitize(raw)

    def save(self, screen_id: int, screen_name: str) -> dict:
        clean = self._sanitize(
            {
                "screen_id": screen_id,
                "screen_name": screen_name,
            }
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(".tmp")
        temp_path.write_text(
            json.dumps(clean, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp_path, self.path)
        return clean

    @staticmethod
    def _sanitize(preference: object) -> dict:
        if not isinstance(preference, dict):
            return default_screen_preference()

        screen_id = preference.get("screen_id")
        if isinstance(screen_id, bool) or not isinstance(screen_id, int):
            screen_id = None

        screen_name = preference.get("screen_name", "")
        if not isinstance(screen_name, str):
            screen_name = ""

        return {
            "screen_id": screen_id,
            "screen_name": screen_name.strip()[:256],
        }
