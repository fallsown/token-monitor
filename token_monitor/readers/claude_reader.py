"""Read token usage from Claude Code conversation files.

Claude Code stores conversations in ~/.claude/projects/<project-path>/<session-id>.jsonl
Each assistant message contains a usage object with per-message token counts
(not cumulative), so we sum all assistant messages for the day.
"""

import json
from datetime import datetime, date
from pathlib import Path

from ..models import SourceType, TokenUsage, SessionUsage


CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"


def read_claude_daily(target_date: date | None = None) -> list[SessionUsage]:
    """Read all Claude Code token usage for the given date.

    Args:
        target_date: The date to read tokens for. Defaults to today (local time).

    Returns:
        List of SessionUsage objects, one per conversation file with usage today.
    """
    if target_date is None:
        target_date = date.today()

    if not CLAUDE_PROJECTS_DIR.exists():
        return []

    # Build the target date range in UTC to cover local timezone properly
    # Claude timestamps are in UTC (ISO 8601 with Z suffix)
    # We compare against local date, so we check if the UTC timestamp falls
    # within the local day. A simpler approach: check both the local date
    # interpretation and the UTC date interpretation.
    target_str = target_date.isoformat()

    sessions = []
    for project_dir in sorted(CLAUDE_PROJECTS_DIR.iterdir()):
        if not project_dir.is_dir():
            continue
        for filepath in sorted(project_dir.glob("*.jsonl")):
            session = _parse_claude_conversation(filepath, target_date, target_str)
            if session is not None:
                sessions.append(session)

    return sessions


def _parse_claude_conversation(
    filepath: Path, target_date: date, target_str: str
) -> SessionUsage | None:
    """Parse a Claude Code conversation file and extract today's token usage.

    Claude stores per-message usage (not cumulative), so we sum all
    assistant messages whose timestamp falls on the target date.
    """
    session_id = filepath.stem
    project = filepath.parent.name
    total_input = 0
    total_output = 0
    total_cache_creation = 0
    total_cache_read = 0
    session_timestamp = None
    found_today = False

    try:
        with open(filepath, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if obj.get("type") != "assistant":
                    continue

                # Check timestamp
                ts_str = obj.get("timestamp", "")
                if not ts_str:
                    continue

                msg_date = _parse_date_from_timestamp(ts_str)
                if msg_date is None or msg_date != target_date:
                    continue

                found_today = True

                # Update session timestamp to the latest message today
                try:
                    session_timestamp = datetime.fromisoformat(
                        ts_str.replace("Z", "+00:00")
                    )
                except ValueError:
                    pass

                # Extract usage (nested inside message object)
                msg = obj.get("message", {})
                usage = msg.get("usage", {})
                total_input += usage.get("input_tokens", 0)
                total_output += usage.get("output_tokens", 0)
                total_cache_creation += usage.get("cache_creation_input_tokens", 0)
                total_cache_read += usage.get("cache_read_input_tokens", 0)

    except (IOError, OSError):
        return None

    if not found_today or (total_input == 0 and total_output == 0):
        return None

    if session_timestamp is None:
        session_timestamp = datetime.now()

    return SessionUsage(
        session_id=session_id,
        source=SourceType.CLAUDE,
        timestamp=session_timestamp,
        usage=TokenUsage(
            input_tokens=total_input,
            output_tokens=total_output,
            cache_creation_tokens=total_cache_creation,
            cache_read_tokens=total_cache_read,
        ),
        project=project,
    )


def _parse_date_from_timestamp(ts_str: str) -> date | None:
    """Parse a Claude ISO timestamp and return the local date.

    Claude timestamps are in UTC (e.g. "2026-06-25T02:42:01.320Z").
    We convert to local time for date comparison.
    """
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        # Convert UTC to local time
        local_dt = dt.astimezone()
        return local_dt.date()
    except (ValueError, TypeError):
        return None
