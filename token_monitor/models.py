"""Data models for token usage tracking."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class SourceType(Enum):
    CODEX = "Codex"
    CLAUDE = "Claude Code"


@dataclass
class TokenUsage:
    """Token usage for a single session or aggregated total."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0  # Codex: cached_input_tokens
    reasoning_tokens: int = 0  # Codex: reasoning_output_tokens
    cache_creation_tokens: int = 0  # Claude: cache_creation_input_tokens
    cache_read_tokens: int = 0  # Claude: cache_read_input_tokens

    @property
    def total_input(self) -> int:
        return self.input_tokens

    @property
    def total_output(self) -> int:
        return self.output_tokens

    @property
    def total_tokens(self) -> int:
        """Total tokens consumed (input + output, excluding cache duplicates)."""
        return self.input_tokens + self.output_tokens

    def add(self, other: "TokenUsage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cached_tokens += other.cached_tokens
        self.reasoning_tokens += other.reasoning_tokens
        self.cache_creation_tokens += other.cache_creation_tokens
        self.cache_read_tokens += other.cache_read_tokens


@dataclass
class SessionUsage:
    """Token usage for a single AI coding session."""

    session_id: str
    source: SourceType
    timestamp: datetime
    usage: TokenUsage
    model: str = ""
    project: str = ""


@dataclass
class DailyReport:
    """Aggregated daily token usage report."""

    date: str  # YYYY-MM-DD
    sessions: list[SessionUsage] = field(default_factory=list)

    @property
    def codex_usage(self) -> TokenUsage:
        total = TokenUsage()
        for s in self.sessions:
            if s.source == SourceType.CODEX:
                total.add(s.usage)
        return total

    @property
    def claude_usage(self) -> TokenUsage:
        total = TokenUsage()
        for s in self.sessions:
            if s.source == SourceType.CLAUDE:
                total.add(s.usage)
        return total

    @property
    def total_usage(self) -> TokenUsage:
        total = TokenUsage()
        for s in self.sessions:
            total.add(s.usage)
        return total

    @property
    def session_count(self) -> int:
        return len(self.sessions)


def format_tokens(n: int) -> str:
    """Format token count with comma-separated exact numbers.

    Examples: 1234 -> '1,234', 4422540 -> '4,422,540'
    """
    return f"{n:,}"
