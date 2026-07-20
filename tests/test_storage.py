import json
import tempfile
import unittest
from pathlib import Path

from token_monitor.storage import (
    ScreenPreferenceStore,
    StateStore,
    default_screen_preference,
    default_state,
)


class StateStoreTests(unittest.TestCase):
    def test_missing_file_returns_empty_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            self.assertEqual(store.load(), default_state())

    def test_save_sanitizes_and_reindexes_tasks(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = StateStore(path)
            saved = store.save(
                {
                    "weekly_notes": [
                        "  shipped release notes  ",
                        "",
                        42,
                        "reviewed rollout plan",
                    ],
                    "tasks": [
                        {
                            "id": "a",
                            "title": " First ",
                            "content": "  First line\nSecond line  ",
                            "column": "doing",
                        },
                        {
                            "id": "b",
                            "title": "Second",
                            "content": 42,
                            "column": "unknown",
                        },
                        {"id": "c", "title": "Third", "column": "doing"},
                        {"id": "d", "title": "   ", "column": "done"},
                    ],
                }
            )

            self.assertEqual(
                saved["weekly_notes"],
                ["shipped release notes", "reviewed rollout plan"],
            )
            self.assertEqual(
                saved["tasks"],
                [
                    {
                        "id": "a",
                        "title": "First",
                        "content": "First line\nSecond line",
                        "column": "doing",
                        "order": 0,
                    },
                    {
                        "id": "b",
                        "title": "Second",
                        "content": "",
                        "column": "todo",
                        "order": 0,
                    },
                    {
                        "id": "c",
                        "title": "Third",
                        "content": "",
                        "column": "doing",
                        "order": 1,
                    },
                ],
            )
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), saved)

    def test_load_migrates_legacy_weekly_note(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            path.write_text(
                json.dumps({"tasks": [], "weekly_note": "  legacy update  "}),
                encoding="utf-8",
            )

            self.assertEqual(
                StateStore(path).load(),
                {"tasks": [], "weekly_notes": ["legacy update"]},
            )

    def test_invalid_json_returns_empty_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            path.write_text("not-json", encoding="utf-8")
            self.assertEqual(StateStore(path).load(), default_state())


class ScreenPreferenceStoreTests(unittest.TestCase):
    def test_missing_file_returns_unset_preference(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ScreenPreferenceStore(Path(temp_dir) / "preferences.json")
            self.assertEqual(store.load(), default_screen_preference())

    def test_save_and_load_screen_binding(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "preferences.json"
            store = ScreenPreferenceStore(path)
            expected = {"screen_id": 42, "screen_name": "Desk Display"}
            self.assertEqual(store.save(42, "  Desk Display  "), expected)
            self.assertEqual(store.load(), expected)


if __name__ == "__main__":
    unittest.main()
