"""Aggregate token usage from multiple AI coding tools."""

from datetime import date

from .models import DailyReport, SessionUsage, format_tokens
from .readers.codex_reader import read_codex_daily
from .readers.claude_reader import read_claude_daily


def get_daily_report(target_date: date | None = None) -> DailyReport:
    """Get aggregated daily token usage from all sources.

    Args:
        target_date: The date to aggregate. Defaults to today.

    Returns:
        DailyReport containing all sessions from all sources.
    """
    if target_date is None:
        target_date = date.today()

    sessions: list[SessionUsage] = []

    # Read Codex sessions
    try:
        codex_sessions = read_codex_daily(target_date)
        sessions.extend(codex_sessions)
    except Exception:
        pass

    # Read Claude sessions
    try:
        claude_sessions = read_claude_daily(target_date)
        sessions.extend(claude_sessions)
    except Exception:
        pass

    return DailyReport(date=target_date.isoformat(), sessions=sessions)


def format_report(report: DailyReport) -> str:
    """Format a daily report as a multi-line string for display."""
    lines = []
    lines.append(f"=== Token Usage: {report.date} ===")
    lines.append(f"Sessions: {report.session_count}")
    lines.append("")

    total = report.total_usage
    lines.append(f"TOTAL: {format_tokens(total.total_tokens)} tokens")
    lines.append(f"  Input:  {format_tokens(total.input_tokens)}")
    lines.append(f"  Output: {format_tokens(total.output_tokens)}")
    lines.append("")

    # Codex breakdown
    codex = report.codex_usage
    if codex.total_tokens > 0:
        codex_sessions = [s for s in report.sessions if s.source.value == "Codex"]
        lines.append(f"Codex ({len(codex_sessions)} sessions):")
        lines.append(f"  Total: {format_tokens(codex.total_tokens)}")
        lines.append(f"  Input: {format_tokens(codex.input_tokens)}")
        lines.append(f"  Output: {format_tokens(codex.output_tokens)}")
        if codex.cached_tokens:
            lines.append(f"  Cached: {format_tokens(codex.cached_tokens)}")
        if codex.reasoning_tokens:
            lines.append(f"  Reasoning: {format_tokens(codex.reasoning_tokens)}")
        lines.append("")

    # Claude breakdown
    claude = report.claude_usage
    if claude.total_tokens > 0:
        claude_sessions = [
            s for s in report.sessions if s.source.value == "Claude Code"
        ]
        lines.append(f"Claude Code ({len(claude_sessions)} sessions):")
        lines.append(f"  Total: {format_tokens(claude.total_tokens)}")
        lines.append(f"  Input: {format_tokens(claude.input_tokens)}")
        lines.append(f"  Output: {format_tokens(claude.output_tokens)}")
        if claude.cache_creation_tokens:
            lines.append(
                f"  Cache Write: {format_tokens(claude.cache_creation_tokens)}"
            )
        if claude.cache_read_tokens:
            lines.append(f"  Cache Read: {format_tokens(claude.cache_read_tokens)}")
        lines.append("")

    return "\n".join(lines)
