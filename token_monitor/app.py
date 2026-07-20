"""macOS menu bar app with a cat status icon and an edge workspace."""

import os

import AppKit
import rumps

from .aggregator import get_daily_report
from .panel import EdgePanelController


DOCK_ICON_PATH = os.path.join(os.path.dirname(__file__), "assets", "icon_dock.png")

REFRESH_INTERVAL = 15  # seconds


class TokenMonitorApp(rumps.App):
    """macOS menu bar app for real-time token usage monitoring."""

    def __init__(self):
        super(TokenMonitorApp, self).__init__(
            name="TokenMonitor",
            title=None,
            icon=None,
            template=True,
            quit_button=None,
        )
        self._install_status_icon()

        # Screen-edge workspace panel
        self.edge_panel = EdgePanelController()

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
        """Refresh token data for the side panel."""
        report = get_daily_report()
        self.edge_panel.update_report(report)
        self._update_menu()

    def _install_status_icon(self):
        """Use a monochrome SF Symbol so the menu bar contains only a cat."""
        image = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            "cat.fill",
            "Token Monitor",
        )
        if image is None:
            self.title = "🐱"
            return

        configuration = (
            AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(
                15,
                AppKit.NSFontWeightMedium,
            )
        )
        configured_image = image.imageWithSymbolConfiguration_(configuration) or image
        configured_image.setTemplate_(True)
        self._icon_nsimage = configured_image

    def _update_menu(self):
        """Rebuild controls without duplicating token statistics in the menu."""
        self.menu.clear()
        self.menu.add(
            rumps.MenuItem(
                "Refresh Data",
                callback=self._manual_refresh,
            )
        )
        self.menu.add(rumps.separator)
        screen_menu = rumps.MenuItem("Panel Screen")
        available_screens = self.edge_panel.available_screens()
        screen_name_counts = {}
        for screen in available_screens:
            screen_name_counts[screen["name"]] = (
                screen_name_counts.get(screen["name"], 0) + 1
            )

        duplicate_indices = {}
        for screen in available_screens:
            name = screen["name"]
            if screen_name_counts[name] > 1:
                duplicate_indices[name] = duplicate_indices.get(name, 0) + 1
                label = f"{name} ({duplicate_indices[name]})"
            else:
                label = name
            item = rumps.MenuItem(
                label,
                callback=lambda _sender, screen_id=screen["id"]: self._select_screen(
                    screen_id
                ),
            )
            item.state = 1 if screen["selected"] else 0
            screen_menu.add(item)
        self.menu.add(screen_menu)
        self.menu.add(rumps.separator)
        self.menu.add(rumps.MenuItem("Open Panel on Left", callback=self._open_left))
        self.menu.add(rumps.MenuItem("Open Panel on Right", callback=self._open_right))
        self.menu.add(rumps.MenuItem("Quit", callback=self._quit))

    def _manual_refresh(self, _sender):
        """Manually trigger a refresh."""
        self._refresh(None)

    def _select_screen(self, screen_id):
        """Persist the one display allowed to trigger the edge panel."""
        if self.edge_panel.select_screen(screen_id):
            self._refresh(None)

    def _open_left(self, _sender):
        """Open and focus the workspace panel on the left edge."""
        self.edge_panel.show("left", activate=True)

    def _open_right(self, _sender):
        """Open and focus the workspace panel on the right edge."""
        self.edge_panel.show("right", activate=True)

    def _quit(self, _sender):
        """Quit the application."""
        self.edge_panel.shutdown()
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
