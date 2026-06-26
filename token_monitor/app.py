"""macOS menu bar application for monitoring daily token usage.

Uses rumps (Ridiculously Uncomplicated macOS Python Statusbar apps).
Shows today's total token count in the menu bar with a custom icon.
Numbers animate with a rolling/count-up effect when they change.
"""

import os
import time
import rumps

from .aggregator import get_daily_report
from .models import DailyReport, format_tokens


ICON_PATH = os.path.join(os.path.dirname(__file__), "assets", "icon.png")
DOCK_ICON_PATH = os.path.join(os.path.dirname(__file__), "assets", "icon_dock.png")

REFRESH_INTERVAL = 15  # seconds
ANIMATION_FPS = 30  # frames per second for number rolling


class TokenMonitorApp(rumps.App):
    """macOS menu bar app for real-time token usage monitoring."""

    def __init__(self):
        super(TokenMonitorApp, self).__init__(
            name="TokenMonitor",
            title="🐹 0 🐶",
            icon=None,
        )
        # Animation state
        self._displayed_total = 0
        self._target_total = 0
        self._anim_start_value = 0
        self._anim_start_time = 0.0
        self._anim_duration = 1.0
        self._anim_timer = None

        # Data refresh timer
        self.refresh_timer = rumps.Timer(self._refresh, REFRESH_INTERVAL)
        self.refresh_timer.start()
        # Initial refresh after short delay
        rumps.Timer(self._initial_refresh, 1).start()

    def _initial_refresh(self, _sender):
        """Run initial refresh after a short delay."""
        self._refresh(None)
        _sender.stop()

    def _refresh(self, _sender):
        """Refresh data and trigger number animation if changed."""
        report = get_daily_report()
        new_total = report.total_usage.total_tokens

        if new_total != self._target_total:
            self._animate_to(new_total)

        self._update_menu(report)

    def _animate_to(self, target: int):
        """Start rolling animation from current displayed value to target."""
        self._target_total = target
        self._anim_start_value = self._displayed_total
        self._anim_start_time = time.time()

        # Scale duration by magnitude of change
        diff = abs(target - self._anim_start_value)
        if diff < 1_000:
            self._anim_duration = 0.4
        elif diff < 100_000:
            self._anim_duration = 0.7
        elif diff < 1_000_000:
            self._anim_duration = 1.0
        else:
            self._anim_duration = 1.5

        if self._anim_timer:
            self._anim_timer.stop()

        interval = 1.0 / ANIMATION_FPS
        self._anim_timer = rumps.Timer(self._anim_tick, interval)
        self._anim_timer.start()

    def _anim_tick(self, _sender):
        """Animation frame: update displayed number with easing."""
        elapsed = time.time() - self._anim_start_time
        progress = min(elapsed / self._anim_duration, 1.0)

        # Ease-out cubic: fast start, smooth deceleration
        # Creates the "rolling then settling" feel
        eased = 1 - (1 - progress) ** 3

        start = self._anim_start_value
        end = self._target_total
        current = int(start + (end - start) * eased)

        self._displayed_total = current
        self.title = f"🐹 {format_tokens(current)} 🐶"

        if progress >= 1.0:
            self._displayed_total = self._target_total
            self.title = f"🐹 {format_tokens(self._target_total)} 🐶"
            _sender.stop()

    def _update_menu(self, report: DailyReport):
        """Rebuild the dropdown menu with combined totals."""
        self.menu.clear()

        total = report.total_usage

        # Header
        self.menu.add(
            rumps.MenuItem(
                f"Today: {format_tokens(total.total_tokens)} tokens",
                callback=None,
            )
        )
        self.menu.add(
            rumps.MenuItem(
                f"    {report.session_count} sessions",
                callback=None,
            )
        )
        self.menu.add(rumps.separator)

        # Breakdown
        self.menu.add(
            rumps.MenuItem(
                f"  Input     {format_tokens(total.input_tokens)}",
                callback=None,
            )
        )
        self.menu.add(
            rumps.MenuItem(
                f"  Output    {format_tokens(total.output_tokens)}",
                callback=None,
            )
        )
        if total.cached_tokens:
            self.menu.add(
                rumps.MenuItem(
                    f"  Cached    {format_tokens(total.cached_tokens)}",
                    callback=None,
                )
            )
        if total.reasoning_tokens:
            self.menu.add(
                rumps.MenuItem(
                    f"  Reasoning {format_tokens(total.reasoning_tokens)}",
                    callback=None,
                )
            )
        if total.cache_creation_tokens:
            self.menu.add(
                rumps.MenuItem(
                    f"  Cache W  {format_tokens(total.cache_creation_tokens)}",
                    callback=None,
                )
            )
        if total.cache_read_tokens:
            self.menu.add(
                rumps.MenuItem(
                    f"  Cache R  {format_tokens(total.cache_read_tokens)}",
                    callback=None,
                )
            )

        # Footer
        self.menu.add(rumps.separator)
        self.menu.add(
            rumps.MenuItem(
                f"🔄  Refresh (every {REFRESH_INTERVAL}s)",
                callback=self._manual_refresh,
            )
        )
        self.menu.add(rumps.MenuItem("Quit", callback=self._quit))

    def _manual_refresh(self, _sender):
        """Manually trigger a refresh."""
        self._refresh(None)

    def _quit(self, _sender):
        """Quit the application."""
        rumps.quit_application()


def _setup_dock_icon():
    """Make the app appear in the macOS Dock with a custom icon."""
    try:
        import AppKit

        ns_app = AppKit.NSApplication.sharedApplication()
        # Regular policy = show in Dock (not just menu bar)
        ns_app.setActivationPolicy_(
            AppKit.NSApplicationActivationPolicyRegular
        )

        # Set custom Dock icon
        if os.path.exists(DOCK_ICON_PATH):
            image = AppKit.NSImage.alloc().initWithContentsOfFile_(
                DOCK_ICON_PATH
            )
            if image:
                ns_app.setApplicationIconImage_(image)
    except Exception:
        pass


def run():
    """Start the macOS menu bar application."""
    _setup_dock_icon()
    app = TokenMonitorApp()
    app.run()
