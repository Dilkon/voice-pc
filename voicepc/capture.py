"""Захват окна (PS Remote Play) через Windows Graphics Capture: работает, даже если окно перекрыто."""
import ctypes
import logging
import threading
import time
from dataclasses import dataclass

import numpy as np
import win32gui
import win32process

log = logging.getLogger(__name__)

DWMWA_CLOAKED = 14


@dataclass
class WindowInfo:
    hwnd: int
    title: str


def _cloaked(hwnd) -> bool:
    v = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:  # noqa: BLE001
        return False
    return v.value != 0


def list_windows() -> list[WindowInfo]:
    """Видимые окна верхнего уровня с заголовком (кроме своего процесса)."""
    own_pid = ctypes.windll.kernel32.GetCurrentProcessId()
    out = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or _cloaked(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd).strip()
        if not title or title in ("Program Manager", "Settings"):
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:  # noqa: BLE001
            pid = 0
        if pid == own_pid:
            return True
        l, t, r, b = win32gui.GetWindowRect(hwnd)
        if r - l < 200 or b - t < 150:
            return True
        out.append(WindowInfo(hwnd, title))
        return True

    win32gui.EnumWindows(cb, None)
    # Remote Play — первым.
    out.sort(key=lambda w: (0 if "remote play" in w.title.lower() else 1, w.title.lower()))
    return out


def is_minimized(hwnd: int) -> bool:
    try:
        return bool(win32gui.IsIconic(hwnd))
    except Exception:  # noqa: BLE001
        return False


class WindowCapture:
    """on_frame(bgra: np.ndarray, now_ms) вызывается не чаще раза в interval_ms из потока захвата."""

    def __init__(self, on_frame, on_closed, interval_ms: int = 50):
        self._on_frame = on_frame
        self._on_closed = on_closed
        self._interval = interval_ms
        self._control = None
        self._stop = threading.Event()
        self.hwnd = 0
        self.last_frame_ms = 0

    def start(self, hwnd: int):
        self.stop()
        from windows_capture import WindowsCapture

        self.hwnd = hwnd
        self._stop.clear()
        cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=hwnd,
                             minimum_update_interval=self._interval)
        stop_flag = self._stop

        @cap.event
        def on_frame_arrived(frame, control):
            if stop_flag.is_set():
                control.stop()
                return
            now = int(time.time() * 1000)
            self.last_frame_ms = now
            try:
                # Буфер кадра переиспользуется: копируем.
                self._on_frame(np.array(frame.frame_buffer, copy=True), now)
            except Exception:  # noqa: BLE001
                log.exception("on_frame")

        @cap.event
        def on_closed():
            if not stop_flag.is_set():
                self._on_closed()

        try:
            self._control = cap.start_free_threaded()
        except Exception:
            # Старые Windows 10 не умеют убирать жёлтую рамку захвата.
            cap = WindowsCapture(cursor_capture=False, window_hwnd=hwnd, minimum_update_interval=self._interval)
            cap.event(on_frame_arrived)
            cap.event(on_closed)
            self._control = cap.start_free_threaded()

    def stop(self):
        self._stop.set()
        c, self._control = self._control, None
        if c is not None:
            try:
                c.stop()
            except Exception:  # noqa: BLE001
                pass
        self.hwnd = 0
