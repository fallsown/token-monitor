"""Read token usage from Codex session files.

Codex stores sessions in ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl
Each file contains event_msg events with payload.type == "token_count".
The total_token_usage field is cumulative per session.
"""

import json
from datetime import datetime, date
from pathlib import Path

from ..models import SourceType, TokenUsage, SessionUsage


CODEX_SESSIONS_DIR = Path.home() / ".codex" / "sessions"


def read_codex_daily(target_date: date | None = None) -> list[SessionUsage]:
    """Read all Codex token usage for the given date.

    Args:
        target_date: The date to read tokens for. Defaults to today.

    Returns:
        List of SessionUsage objects, one per session file found.
    """
    if target_date is None:
        target_date = date.today()

    year = target_date.strftime("%Y")
    month = target_date.strftime("%m")
    day = target_date.strftime("%d")

    date_dir = CODEX_SESSIONS_DIR / year / month / day
    if not date_dir.exists():
        return []

    sessions = []
    for filepath in sorted(date_dir.glob("*.jsonl")):
        session = _parse_codex_session(filepath)
        if session is not None:
            sessions.append(session)

    return sessions


def _parse_codex_session(filepath: Path) -> SessionUsage | None:
    """Parse a single Codex session file and extract token usage.

    Returns the session with the maximum total_token_usage found
    (since it's cumulative, the last/highest value is the final count).
    """
    max_input = 0
    max_output = 0
    max_cached = 0
    max_reasoning = 0
    max_total = 0
    session_id = filepath.stem
    session_timestamp = None
    model = ""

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

                # Extract token usage
                if obj.get("type") == "event_msg":
                    payload = obj.get("payload", {})
                    if payload.get("type") == "token_count":
                        info = payload.get("info", {})
                        total_usage = info.get("total_token_usage", {})
                        current_total = total_usage.get("total_tokens", 0)

                        if current_total >= max_total:
                            max_total = current_total
                            max_input = total_usage.get("input_tokens", 0)
                            max_output = total_usage.get("output_tokens", 0)
                            max_cached = total_usage.get("cached_input_tokens", 0)
                            max_reasoning = total_usage.get(
                                "reasoning_output_tokens", 0
                            )

                        # Update timestamp from event
                        ts_str = obj.get("timestamp", "")
                        if ts_str:
                            try:
                                session_timestamp = datetime.fromisoformat(
                                    ts_str.replace("Z", "+00:00")
                                )
                            except ValueError:
                                pass

    except (IOError, OSError):
        return None

    if max_total == 0:
        return None

    if session_timestamp is None:
        session_timestamp = datetime.now()

    return SessionUsage(
        session_id=session_id,
        source=SourceType.CODEX,
        timestamp=session_timestamp,
        usage=TokenUsage(
            input_tokens=max_input,
            output_tokens=max_output,
            cached_tokens=max_cached,
            reasoning_tokens=max_reasoning,
        ),
        model=model,
    )
