"""Окно WorkSpaces, ввод (клики/клавиши) и быстрый захват экрана через mss."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

import numpy as np
from PIL import Image

_user32 = ctypes.windll.user32
_EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


def find_window(class_contains: str = "appstreamclient", min_width: int = 800) -> int:
    found = {}

    def cb(hwnd, _):
        if not _user32.IsWindowVisible(hwnd):
            return True
        cls = ctypes.create_unicode_buffer(256)
        _user32.GetClassNameW(hwnd, cls, 256)
        r = wintypes.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(r))
        if class_contains in cls.value and (r.right - r.left) >= min_width:
            found["hwnd"] = hwnd
        return True

    _user32.EnumWindows(_EnumProc(cb), 0)
    if "hwnd" not in found:
        raise RuntimeError("окно WorkSpaces не найдено")
    return found["hwnd"]


def focus_window(hwnd: int, settle: float = 0.4) -> None:
    _user32.SetForegroundWindow(hwnd)
    time.sleep(settle)


class Input:
    """Синтетический ввод. Работает только с активным окном WorkSpaces."""

    def __init__(self, hwnd: int | None = None, cfg: dict | None = None):
        if hwnd is None:
            w = (cfg or {}).get("window", {})
            hwnd = find_window(w.get("class_contains", "appstreamclient"), w.get("min_width", 800))
        self.hwnd = hwnd
        focus_window(hwnd)

    def click(self, x: int, y: int, wait: float = 0.15, button: str = "left") -> None:
        _user32.SetCursorPos(int(x), int(y))
        time.sleep(0.03)
        down, up = (0x0002, 0x0004) if button == "left" else (0x0008, 0x0010)
        _user32.mouse_event(down, 0, 0, 0, 0)
        time.sleep(0.05)
        _user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(wait)

    def key(self, vk: int, hold: float = 0.04) -> None:
        _user32.keybd_event(vk, 0, 0, 0)
        time.sleep(hold)
        _user32.keybd_event(vk, 0, 2, 0)

    def hotkey(self, *vks: int, hold: float = 0.06) -> None:
        """Комбинация клавиш, например hotkey(0x12, 0x7A) для Alt+F11."""
        for vk in vks:
            _user32.keybd_event(vk, 0, 0, 0)
            time.sleep(hold)
        for vk in reversed(vks):
            _user32.keybd_event(vk, 0, 2, 0)
            time.sleep(0.05)

    def move(self, x: int, y: int) -> None:
        _user32.SetCursorPos(int(x), int(y))


class Grabber:
    """Захват прямоугольной области экрана в RGB numpy-массив."""

    def __init__(self):
        import mss

        self._sct = mss.MSS()

    def rgb(self, bbox: tuple[int, int, int, int]) -> np.ndarray:
        x1, y1, x2, y2 = bbox
        shot = self._sct.grab({"left": x1, "top": y1, "width": x2 - x1, "height": y2 - y1})
        arr = np.asarray(shot)[:, :, :3]
        return np.ascontiguousarray(arr[:, :, ::-1])

    def close(self) -> None:
        try:
            self._sct.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def to_pil(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(arr)
