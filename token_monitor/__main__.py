"""CLI entry point for token monitor.

Usage:
    python -m token_monitor          # Start macOS menu bar app
    python -m token_monitor --cli    # Print one-time report to terminal
"""

import argparse
import sys

from .aggregator import get_daily_report, format_report
from .models import format_tokens


def run_cli():
    """Print a one-time token usage report to the terminal."""
    report = get_daily_report()
    print(format_report(report))

    # Also show per-session details
    if report.sessions:
        print("--- Sessions ---")
        for s in sorted(report.sessions, key=lambda x: x.timestamp, reverse=True):
            src = s.source.value
            sid = s.session_id[:16]
            total = format_tokens(s.usage.total_tokens)
            model = f" [{s.model}]" if s.model else ""
            proj = f" ({s.project})" if s.project else ""
            ts = s.timestamp.strftime("%H:%M:%S")
            print(f"  {ts} {src:12s} {sid}  {total:>10s}{model}{proj}")


def run_menu_bar():
    """Start the macOS menu bar application."""
    try:
        from .app import run as run_app

        run_app()
    except ImportError:
        print("Error: rumps is not installed. Install with: pip install rumps")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Token Monitor - Track daily AI token usage on macOS"
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Print report to terminal instead of starting menu bar app",
    )
    args = parser.parse_args()

    if args.cli:
        run_cli()
    else:
        run_menu_bar()


if __name__ == "__main__":
    main()
