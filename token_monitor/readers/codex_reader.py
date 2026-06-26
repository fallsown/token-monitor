"""Read token usage from Codex session files.

Codex stores sessions in ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl
Each file contains event_msg events with payload.type == "token_count".
The total_token_usage field is cumulative per session (not per day).

IMPORTANT: Codex app reuses session files across days. A conversation
started on June 24 will keep appending to the June 24 file even on June 26.
So we must scan ALL session files modified today, not just today's directory.

To get today's usage from a cross-day session:
  today_tokens = latest_total_today - last_total_before_today
"""

import json
import os
from datetime import datetime, date, time
from pathlib import Path

from ..models import SourceType, TokenUsage, SessionUsage


CODEX_SESSIONS_DIR = Path.home() / ".codex" / "sessions"


def read_codex_daily(target_date: date | None = None) -> list[SessionUsage]:
    """Read all Codex token usage for the given date.

    Scans ALL session files modified on or after the target date,
    not just the target date's directory, because Codex app reuses
    session files across multiple days.

    Args:
        target_date: The date to read tokens for. Defaults to today.

    Returns:
        List of SessionUsage objects with today's incremental token usage.
    """
    if target_date is None:
        target_date = date.today()

    if not CODEX_SESSIONS_DIR.exists():
        return []

    # Start of target day in local time
    day_start = datetime.combine(target_date, time.min)

    sessions = []
    for filepath in _find_recent_session_files(target_date):
        session = _parse_codex_session_for_date(filepath, target_date, day_start)
        if session is not None:
            sessions.append(session)

    return sessions


def _find_recent_session_files(target_date: date) -> list[Path]:
    """Find all session files modified on or after the start of target_date.

    We scan all date directories because Codex app appends to old session
    files when continuing conversations across days.
    """
    day_start_timestamp = datetime.combine(target_date, time.min).timestamp()

    result = []
    for filepath in CODEX_SESSIONS_DIR.rglob("*.jsonl"):
        try:
            mtime = filepath.stat().st_mtime
            if mtime >= day_start_timestamp:
                result.append(filepath)
        except OSError:
            continue

    return sorted(result)


def _parse_codex_session_for_date(
    filepath: Path, target_date: date, day_start: datetime
) -> SessionUsage | None:
    """Parse a Codex session file and extract token usage for the target date.

    Calculates today's incremental usage by finding:
    - The last token_count event before today (baseline)
    - The latest token_count event today
    - Today's usage = latest_today - baseline

    If the session started today, baseline = 0.
    """
    session_id = filepath.stem
    session_timestamp = None
    model = ""

    # Track baseline (last event before today) and latest (last event today)
    baseline_input = 0
    baseline_output = 0
    baseline_cached = 0
    baseline_reasoning = 0
    baseline_total = 0

    latest_input = 0
    latest_output = 0
    latest_cached = 0
    latest_reasoning = 0
    latest_total = 0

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

                # Extract session metadata
                if obj.get("type") == "session_meta":
                    payload = obj.get("payload", {})
                    session_id = payload.get("id", session_id)
                    model = payload.get("model", "")
                    ts_str = payload.get("timestamp", "")
                    if ts_str:
                        try:
                            session_timestamp = datetime.fromisoformat(
                                ts_str.replace("Z", "+00:00")
                            )
                        except ValueError:
                            pass
                    continue

                # Extract token usage events
                if obj.get("type") != "event_msg":
                    continue

                payload = obj.get("payload", {})
                if payload.get("type") != "token_count":
                    continue

                info = payload.get("info") or {}
                total_usage = info.get("total_token_usage") or {}

                current_input = total_usage.get("input_tokens", 0)
                current_output = total_usage.get("output_tokens", 0)
                current_cached = total_usage.get("cached_input_tokens", 0)
                current_reasoning = total_usage.get("reasoning_output_tokens", 0)
                current_total = total_usage.get("total_tokens", 0)

                # Check if this event is from today
                ts_str = obj.get("timestamp", "")
                event_today = False
                if ts_str:
                    try:
                        event_dt = datetime.fromisoformat(
                            ts_str.replace("Z", "+00:00")
                        ).astimezone()
                        session_timestamp = event_dt
                        event_today = event_dt.date() == target_date
                    except ValueError:
                        pass

                if event_today:
                    found_today = True
                    # Update latest (today's max)
                    if current_total >= latest_total:
                        latest_input = current_input
                        latest_output = current_output
                        latest_cached = current_cached
                        latest_reasoning = current_reasoning
                        latest_total = current_total
                else:
                    # Update baseline (last event before today)
                    if current_total >= baseline_total:
                        baseline_input = current_input
                        baseline_output = current_output
                        baseline_cached = current_cached
                        baseline_reasoning = current_reasoning
                        baseline_total = current_total

    except (IOError, OSError):
        return None

    if not found_today:
        return None

    if session_timestamp is None:
        session_timestamp = datetime.now()

    # Calculate today's incremental usage
    today_input = max(0, latest_input - baseline_input)
    today_output = max(0, latest_output - baseline_output)
    today_cached = max(0, latest_cached - baseline_cached)
    today_reasoning = max(0, latest_reasoning - baseline_reasoning)

    if today_input == 0 and today_output == 0:
        return None

    return SessionUsage(
        session_id=session_id,
        source=SourceType.CODEX,
        timestamp=session_timestamp,
        usage=TokenUsage(
            input_tokens=today_input,
            output_tokens=today_output,
            cached_tokens=today_cached,
            reasoning_tokens=today_reasoning,
        ),
        model=model,
    )
