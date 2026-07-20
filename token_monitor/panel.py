"""Native macOS edge panel backed by a local WKWebView interface."""

from __future__ import annotations

import json
import time
from pathlib import Path

import AppKit
import Foundation
import WebKit
import objc
import rumps

from .models import DailyReport
from .storage import ScreenPreferenceStore, StateStore


PANEL_WIDTH = 760
PANEL_MARGIN = 12
EDGE_TRIGGER_DISTANCE = 2
EDGE_RESET_DISTANCE = 18
EDGE_DWELL_SECONDS = 0.18
AUTO_HIDE_DELAY_SECONDS = 0.55
POINTER_POLL_INTERVAL = 0.08


def _to_python(value):
    """Convert Foundation collections into JSON-compatible Python values."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "items"):
        return {str(key): _to_python(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)) or hasattr(value, "objectAtIndex_"):
        return [_to_python(item) for item in value]
    return str(value)


def report_payload(report: DailyReport) -> dict:
    """Return the compact token payload consumed by the side panel."""
    usage = report.total_usage
    return {
        "date": report.date,
        "session_count": report.session_count,
        "total": usage.total_tokens,
        "input": usage.input_tokens,
        "output": usage.output_tokens,
        "cached": usage.cached_tokens + usage.cache_read_tokens,
    }


class EdgePanel(AppKit.NSPanel):
    """Borderless panel that can still accept keyboard and text input."""

    def canBecomeKeyWindow(self):
        return True

    def canBecomeMainWindow(self):
        return True


class ScriptMessageHandler(
    Foundation.NSObject,
    protocols=[objc.protocolNamed("WKScriptMessageHandler")],
):
    """Forward WKWebView script messages to a Python callback."""

    def initWithCallback_(self, callback):
        self = objc.super(ScriptMessageHandler, self).init()
        if self is None:
            return None
        self._callback = callback
        return self

    def userContentController_didReceiveScriptMessage_(self, _controller, message):
        self._callback(_to_python(message.body()))


class EdgePanelController:
    """Own the screen-edge trigger, panel window, WebKit bridge, and local state."""

    def __init__(self, screen_preferences: ScreenPreferenceStore | None = None):
        self._store = StateStore()
        self._screen_preferences = screen_preferences or ScreenPreferenceStore()
        screen_preference = self._screen_preferences.load()
        self._selected_screen_id = screen_preference["screen_id"]
        self._selected_screen_name = screen_preference["screen_name"]
        self._report = None
        self._web_ready = False
        self._visible = False
        self._edge = "right"
        self._screen_name = ""
        self._active_screen_id = None
        self._active_visible_frame = None
        self._candidate_trigger = None
        self._candidate_since = None
        self._outside_since = None
        self._blocked_trigger = None

        self._ensure_selected_screen()

        self._panel, self._webview, self._message_handler = self._build_panel()
        self._install_click_monitors()
        self._pointer_timer = rumps.Timer(self._poll_pointer, POINTER_POLL_INTERVAL)
        self._pointer_timer.start()

    def _build_panel(self):
        initial_frame = Foundation.NSMakeRect(0, 0, PANEL_WIDTH, 800)
        panel = EdgePanel.alloc().initWithContentRect_styleMask_backing_defer_(
            initial_frame,
            AppKit.NSWindowStyleMaskBorderless,
            AppKit.NSBackingStoreBuffered,
            False,
        )
        panel.setReleasedWhenClosed_(False)
        panel.setFloatingPanel_(True)
        panel.setLevel_(AppKit.NSFloatingWindowLevel)
        panel.setHidesOnDeactivate_(False)
        panel.setOpaque_(False)
        panel.setBackgroundColor_(AppKit.NSColor.clearColor())
        panel.setHasShadow_(True)
        panel.setCollectionBehavior_(
            AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
            | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
        )

        configuration = WebKit.WKWebViewConfiguration.alloc().init()
        message_handler = ScriptMessageHandler.alloc().initWithCallback_(
            self._handle_message
        )
        configuration.userContentController().addScriptMessageHandler_name_(
            message_handler,
            "tokenMonitor",
        )

        webview = WebKit.WKWebView.alloc().initWithFrame_configuration_(
            initial_frame,
            configuration,
        )
        webview.setAutoresizingMask_(
            AppKit.NSViewWidthSizable | AppKit.NSViewHeightSizable
        )
        panel.contentView().addSubview_(webview)

        project_root = Path(__file__).resolve().parent.parent
        ui_path = Path(__file__).resolve().parent / "ui" / "index.html"
        file_url = Foundation.NSURL.fileURLWithPath_(str(ui_path))
        root_url = Foundation.NSURL.fileURLWithPath_(str(project_root))
        webview.loadFileURL_allowingReadAccessToURL_(file_url, root_url)
        return panel, webview, message_handler

    def _install_click_monitors(self):
        click_mask = (
            AppKit.NSEventMaskLeftMouseDown
            | AppKit.NSEventMaskRightMouseDown
            | AppKit.NSEventMaskOtherMouseDown
        )
        self._global_click_monitor = (
            AppKit.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                click_mask,
                self._handle_global_click,
            )
        )
        self._local_click_monitor = (
            AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
                click_mask,
                self._handle_local_click,
            )
        )

    def update_report(self, report: DailyReport):
        self._report = report_payload(report)
        if self._web_ready:
            self._send_payload({"report": self._report})

    def show(self, edge: str = "right", activate: bool = False, screen=None):
        if edge not in ("left", "right"):
            edge = "right"

        if screen is None:
            screen = self._selected_screen()
        elif self._screen_id(screen) != self._selected_screen_id:
            screen = self._selected_screen()
        if screen is None:
            return

        visible_frame = screen.visibleFrame()
        width = min(PANEL_WIDTH, visible_frame.size.width - PANEL_MARGIN * 2)
        height = visible_frame.size.height - PANEL_MARGIN * 2
        target_x = (
            visible_frame.origin.x + PANEL_MARGIN
            if edge == "left"
            else visible_frame.origin.x + visible_frame.size.width - width - PANEL_MARGIN
        )
        target_y = visible_frame.origin.y + PANEL_MARGIN
        hidden_x = (
            visible_frame.origin.x - width - PANEL_MARGIN
            if edge == "left"
            else visible_frame.origin.x + visible_frame.size.width + PANEL_MARGIN
        )

        start_frame = Foundation.NSMakeRect(hidden_x, target_y, width, height)
        target_frame = Foundation.NSMakeRect(target_x, target_y, width, height)
        self._edge = edge
        self._screen_name = screen.localizedName()
        self._active_screen_id = self._screen_id(screen)
        self._active_visible_frame = visible_frame
        self._panel.setFrame_display_(start_frame, False)
        self._panel.setAlphaValue_(0.0)
        self._panel.orderFrontRegardless()
        self._visible = True
        self._outside_since = None

        if activate:
            AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
            self._panel.makeKeyAndOrderFront_(None)

        def animate(context):
            context.setDuration_(0.22)
            self._panel.animator().setFrame_display_(target_frame, True)
            self._panel.animator().setAlphaValue_(1.0)

        AppKit.NSAnimationContext.runAnimationGroup_completionHandler_(animate, None)
        if self._web_ready:
            self._send_payload(
                {
                    "edge": edge,
                    "screen_name": self._screen_name,
                }
            )

    def hide(self):
        if not self._visible:
            return

        frame = self._panel.frame()
        visible_frame = self._active_visible_frame
        if visible_frame is None:
            self._panel.orderOut_(None)
            self._visible = False
            return

        hidden_x = (
            visible_frame.origin.x - frame.size.width - PANEL_MARGIN
            if self._edge == "left"
            else visible_frame.origin.x + visible_frame.size.width + PANEL_MARGIN
        )
        hidden_frame = Foundation.NSMakeRect(
            hidden_x,
            frame.origin.y,
            frame.size.width,
            frame.size.height,
        )
        self._blocked_trigger = (self._active_screen_id, self._edge)
        self._visible = False

        def animate(context):
            context.setDuration_(0.16)
            self._panel.animator().setFrame_display_(hidden_frame, True)
            self._panel.animator().setAlphaValue_(0.0)

        def finish():
            self._panel.orderOut_(None)

        AppKit.NSAnimationContext.runAnimationGroup_completionHandler_(animate, finish)

    def shutdown(self):
        self._pointer_timer.stop()
        if self._global_click_monitor is not None:
            AppKit.NSEvent.removeMonitor_(self._global_click_monitor)
            self._global_click_monitor = None
        if self._local_click_monitor is not None:
            AppKit.NSEvent.removeMonitor_(self._local_click_monitor)
            self._local_click_monitor = None
        self._panel.orderOut_(None)

    def _handle_global_click(self, _event):
        self._hide_for_click_at(AppKit.NSEvent.mouseLocation())

    def _handle_local_click(self, event):
        self._hide_for_click_at(AppKit.NSEvent.mouseLocation())
        return event

    def _hide_for_click_at(self, point):
        if self._visible and not self._point_inside_panel(point):
            self.hide()

    def _poll_pointer(self, _sender):
        now = time.monotonic()
        mouse = AppKit.NSEvent.mouseLocation()
        screen = self._screen_at_point(mouse)
        if screen is None:
            return

        screen_id = self._screen_id(screen)
        selected_screen = self._selected_screen()
        if selected_screen is None or screen_id != self._screen_id(selected_screen):
            self._candidate_trigger = None
            self._candidate_since = None
            return

        screen_frame = screen.frame()
        left_edge = screen_frame.origin.x
        right_edge = screen_frame.origin.x + screen_frame.size.width
        bottom_edge = screen_frame.origin.y
        top_edge = screen_frame.origin.y + screen_frame.size.height

        if self._visible:
            if self._point_inside_panel(mouse) or self._panel.isKeyWindow():
                self._outside_since = None
                return
            if self._outside_since is None:
                self._outside_since = now
            elif now - self._outside_since >= AUTO_HIDE_DELAY_SECONDS:
                self.hide()
            return

        if self._blocked_trigger == (screen_id, "left"):
            if mouse.x <= left_edge + EDGE_RESET_DISTANCE:
                return
            self._blocked_trigger = None
        elif self._blocked_trigger == (screen_id, "right"):
            if mouse.x >= right_edge - EDGE_RESET_DISTANCE:
                return
            self._blocked_trigger = None
        elif self._blocked_trigger is not None:
            self._blocked_trigger = None

        edge = None
        away_from_corners = (
            mouse.y >= bottom_edge + EDGE_RESET_DISTANCE
            and mouse.y <= top_edge - EDGE_RESET_DISTANCE
        )
        if away_from_corners and mouse.x <= left_edge + EDGE_TRIGGER_DISTANCE:
            edge = "left"
        elif away_from_corners and mouse.x >= right_edge - EDGE_TRIGGER_DISTANCE:
            edge = "right"

        if edge is None:
            self._candidate_trigger = None
            self._candidate_since = None
            return

        trigger = (screen_id, edge)
        if trigger != self._candidate_trigger:
            self._candidate_trigger = trigger
            self._candidate_since = now
            return

        if self._candidate_since and now - self._candidate_since >= EDGE_DWELL_SECONDS:
            self._candidate_trigger = None
            self._candidate_since = None
            self.show(edge, screen=screen)

    @staticmethod
    def _screen_id(screen):
        return int(screen.deviceDescription().get("NSScreenNumber", 0))

    @staticmethod
    def _point_inside_frame(point, frame) -> bool:
        return (
            frame.origin.x <= point.x < frame.origin.x + frame.size.width
            and frame.origin.y <= point.y < frame.origin.y + frame.size.height
        )

    def _screen_at_point(self, point):
        for screen in AppKit.NSScreen.screens():
            if self._point_inside_frame(point, screen.frame()):
                return screen
        return None

    def available_screens(self) -> list[dict]:
        """Return connected displays and the current single selection."""
        selected = self._selected_screen()
        selected_id = self._screen_id(selected) if selected is not None else None
        return [
            {
                "id": self._screen_id(screen),
                "name": screen.localizedName(),
                "selected": self._screen_id(screen) == selected_id,
            }
            for screen in AppKit.NSScreen.screens()
        ]

    def select_screen(self, screen_id: int) -> bool:
        """Bind edge activation to exactly one connected display."""
        for screen in AppKit.NSScreen.screens():
            if self._screen_id(screen) != screen_id:
                continue

            if self._visible:
                self.hide()
            self._selected_screen_id = screen_id
            self._selected_screen_name = screen.localizedName()
            self._candidate_trigger = None
            self._candidate_since = None
            self._blocked_trigger = None
            self._screen_preferences.save(
                self._selected_screen_id,
                self._selected_screen_name,
            )
            return True
        return False

    def _ensure_selected_screen(self):
        if self._resolve_selected_screen() is not None:
            return

        screen = AppKit.NSScreen.mainScreen()
        if screen is None:
            screens = list(AppKit.NSScreen.screens())
            screen = screens[0] if screens else None
        if screen is not None:
            self._selected_screen_id = self._screen_id(screen)
            self._selected_screen_name = screen.localizedName()
            self._screen_preferences.save(
                self._selected_screen_id,
                self._selected_screen_name,
            )

    def _selected_screen(self):
        screen = self._resolve_selected_screen()
        if screen is not None:
            current_id = self._screen_id(screen)
            if current_id != self._selected_screen_id:
                self._selected_screen_id = current_id
                self._screen_preferences.save(
                    self._selected_screen_id,
                    self._selected_screen_name,
                )
            return screen

        self._ensure_selected_screen()
        return self._resolve_selected_screen()

    def _resolve_selected_screen(self):
        screens = list(AppKit.NSScreen.screens())
        for screen in screens:
            if (
                self._screen_id(screen) == self._selected_screen_id
                and (
                    not self._selected_screen_name
                    or screen.localizedName() == self._selected_screen_name
                )
            ):
                return screen
        if self._selected_screen_name:
            for screen in screens:
                if screen.localizedName() == self._selected_screen_name:
                    return screen
        return None

    def _point_inside_panel(self, point) -> bool:
        frame = self._panel.frame()
        return (
            frame.origin.x <= point.x <= frame.origin.x + frame.size.width
            and frame.origin.y <= point.y <= frame.origin.y + frame.size.height
        )

    def _handle_message(self, message):
        if not isinstance(message, dict):
            return

        message_type = message.get("type")
        if message_type == "ready":
            self._web_ready = True
            self._send_payload(
                {
                    "state": self._store.load(),
                    "report": self._report,
                    "edge": self._edge,
                    "screen_name": self._screen_name,
                }
            )
            return

        if message_type == "saveState":
            try:
                self._store.save(message.get("state", {}))
            except OSError:
                self._send_javascript("didSaveState", {"ok": False})
            else:
                self._send_javascript("didSaveState", {"ok": True})
            return

        if message_type == "hide":
            self.hide()

    def _send_payload(self, payload: dict):
        self._send_javascript("receivePayload", payload)

    def _send_javascript(self, method: str, payload: dict):
        encoded = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
        script = f"window.tokenMonitor.{method}({encoded});"
        self._webview.evaluateJavaScript_completionHandler_(script, None)
