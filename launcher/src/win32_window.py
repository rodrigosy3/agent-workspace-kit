"""Control de opacidad real de ventana en Windows vía Win32 (WS_EX_LAYERED / LWA_ALPHA)."""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Any

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x00000002


def _resolve_hwnd_from_window(window: Any) -> int:
    """Intenta obtener el HWND nativo directamente desde la instancia de pywebview."""
    if window is None:
        return 0

    try:
        native = getattr(window, "native", None)
        if native is not None:
            handle = getattr(native, "Handle", None)
            if handle is not None:
                if hasattr(handle, "ToInt64"):
                    return int(handle.ToInt64())
                if hasattr(handle, "ToInt32"):
                    return int(handle.ToInt32())
                return int(handle)
    except Exception:
        pass
    return 0


def _find_hwnd_by_title_or_pid(window_title: str) -> int:
    """Busca el HWND por título o enumerando ventanas visibles del proceso actual."""
    if sys.platform != "win32":
        return 0

    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND

        if window_title:
            hwnd = int(user32.FindWindowW(None, window_title) or 0)
            if hwnd:
                return hwnd

        current_pid = os.getpid()
        found_hwnd = 0

        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd: int, _lparam: int) -> bool:
            nonlocal found_hwnd
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == current_pid:
                found_hwnd = int(hwnd)
                return False
            return True

        user32.EnumWindows(WNDENUMPROC(callback), 0)
        return found_hwnd
    except Exception:
        return 0


def apply_window_opacity(
    window: Any,
    enabled: bool,
    opacity_level: float = 0.84,
    window_title: str = "",
) -> bool:
    """Aplica o restaura opacidad Win32 en la ventana activa degradando silenciosamente ante fallos."""
    if sys.platform != "win32":
        return False

    hwnd = _resolve_hwnd_from_window(window) or _find_hwnd_by_title_or_pid(window_title)
    if not hwnd:
        return False

    clamped = max(0.45, min(1.0, float(opacity_level)))
    alpha = int(round(clamped * 255)) if enabled else 255

    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        user32.SetLayeredWindowAttributes.argtypes = [
            wintypes.HWND,
            wintypes.COLORREF,
            wintypes.BYTE,
            wintypes.DWORD,
        ]
        user32.SetLayeredWindowAttributes.restype = wintypes.BOOL

        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if not (ex_style & WS_EX_LAYERED):
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_LAYERED)

        ok = bool(user32.SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA))
        return ok
    except Exception:
        return False
