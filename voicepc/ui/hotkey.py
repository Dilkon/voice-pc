"""Глобальная клавиша Win+F9: работает, даже когда активно окно игры."""
import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger(__name__)
NAME = "Win+F9"
WM_HOTKEY = 0x0312
MOD_WIN, MOD_NOREPEAT = 0x0008, 0x4000
VK_F9 = 0x78
_ID = 1
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]


def register(hwnd: int) -> bool:
    """False — сочетание уже занято другой программой (или второй копией Voice PC)."""
    ok = bool(_user32.RegisterHotKey(hwnd, _ID, MOD_WIN | MOD_NOREPEAT, VK_F9))
    if not ok:
        log.warning("%s: не удалось занять, ошибка %s", NAME, ctypes.get_last_error())
    return ok


def unregister(hwnd: int):
    _user32.UnregisterHotKey(hwnd, _ID)


def is_hotkey(event_type, message) -> bool:
    """Для QWidget.nativeEvent: пришло ли нажатие нашей клавиши."""
    if bytes(event_type) != b"windows_generic_MSG":
        return False
    msg = wintypes.MSG.from_address(int(message))
    return msg.message == WM_HOTKEY and msg.wParam == _ID
