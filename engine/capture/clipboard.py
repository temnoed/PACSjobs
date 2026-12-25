"""Захват серии через буфер обмена PACS (основной метод).

Images Only + шаг Down; кадр берётся из буфера обмена вьювера:
    Down -> Ctrl+C в PACS (удержание 80/100 мс) -> пауза синхронизации
    -> локальный Ctrl+V в скрытое окно Tk (WorkSpaces отдаёт картинку
    в локальный буфер только по локальной вставке) -> PIL -> numpy RGB.

Кадры копятся в RAM. Перед любой записью на диск шапка (ФИО/ID) закрашивается
чёрным на всех кадрах (engine.imaging.anonymize), затем пишутся raw/sheets.
Если буфер не отдал кадр после повторов — откат на скриншот области кадра.
"""
from __future__ import annotations

import ctypes
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageGrab

from ..common import paths, win32
from ..imaging import anonymize as anon
from ..imaging import sheets as sheet_tools
from .images_only import CaptureError, VK_ALT, VK_DOWN, VK_F11, _changed, _identical, detect_frame_region

_user32 = ctypes.windll.user32
_user32.GetClipboardSequenceNumber.restype = ctypes.c_ulong

VK_CONTROL = 0x11
VK_C = 0x43
VK_V = 0x56

# Удалённый PACS не успевает обработать слишком короткое нажатие Ctrl+C.
CTRL_C_CTRL_HOLD = 0.08
CTRL_C_HOLD = 0.10
CTRL_C_GAP = 0.03
# Локальная вставка в окно-триггер может быть быстрой.
PASTE_CTRL_HOLD = 0.03
PASTE_HOLD = 0.05
PASTE_GAP = 0.03


def clipboard_seq() -> int:
    return int(_user32.GetClipboardSequenceNumber())


def read_clipboard_image() -> np.ndarray | None:
    """Картинка из локального буфера как numpy RGB (None — нет картинки)."""
    try:
        r = ImageGrab.grabclipboard()
    except Exception:
        return None
    if r is None or isinstance(r, list):
        return None
    try:
        return np.asarray(r.convert("RGB"), dtype=np.uint8).copy()
    except Exception:
        return None


def clear_clipboard() -> bool:
    """Очистить локальный буфер обмена (чтобы кадр с шапкой не остался в нём)."""
    for _ in range(20):
        if _user32.OpenClipboard(None):
            _user32.EmptyClipboard()
            _user32.CloseClipboard()
            return True
        time.sleep(0.05)
    return False


def send_ctrl_c() -> None:
    _user32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(CTRL_C_CTRL_HOLD)
    _user32.keybd_event(VK_C, 0, 0, 0)
    time.sleep(CTRL_C_HOLD)
    _user32.keybd_event(VK_C, 0, 2, 0)
    time.sleep(CTRL_C_GAP)
    _user32.keybd_event(VK_CONTROL, 0, 2, 0)


def _send_local_paste() -> None:
    _user32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(PASTE_CTRL_HOLD)
    _user32.keybd_event(VK_V, 0, 0, 0)
    time.sleep(PASTE_HOLD)
    _user32.keybd_event(VK_V, 0, 2, 0)
    time.sleep(PASTE_GAP)
    _user32.keybd_event(VK_CONTROL, 0, 2, 0)


class ClipboardSink:
    """Крошечное локальное окно-триггер: локальный Ctrl+V заставляет WorkSpaces
    отдать скопированную в PACS картинку в локальный буфер обмена."""

    def __init__(self):
        import tkinter as tk

        self.root = tk.Tk()
        self.root.title("PACS clipboard sink")
        self.root.geometry("260x140+40+40")
        self.root.attributes("-topmost", True)
        self._text = tk.Text(self.root)
        self._text.pack(fill="both", expand=True)
        self.root.update()
        self.hwnd = _user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        self.root.withdraw()
        self.root.update()

    def trigger(self, timeout: float = 1.5, retry_interval: float = 0.32,
                max_pastes: int = 4) -> np.ndarray | None:
        seq_before = clipboard_seq()
        self.root.deiconify()
        self.root.lift()
        self.root.update()
        _user32.SetForegroundWindow(self.hwnd)
        self.root.focus_force()
        self.root.update()
        time.sleep(0.06)
        # Не отправляем Ctrl+V, если фокус не у нашего окна (чтобы не вставить в PACS).
        if _user32.GetForegroundWindow() != self.hwnd:
            self.root.withdraw()
            self.root.update()
            return None

        _send_local_paste()
        t0 = time.perf_counter()
        img = None
        pastes = 1
        last_paste = 0.0
        try:
            while time.perf_counter() - t0 < timeout:
                self.root.update()
                if clipboard_seq() != seq_before:
                    cur = read_clipboard_image()
                    if cur is not None:
                        img = cur
                        break
                elapsed = time.perf_counter() - t0
                if pastes < max_pastes and elapsed - last_paste > retry_interval:
                    pastes += 1
                    last_paste = elapsed
                    _send_local_paste()
                time.sleep(0.02)
        finally:
            try:
                self.root.withdraw()
                self.root.update()
            except Exception:
                pass
        return img

    def close(self) -> None:
        try:
            self.root.withdraw()
            self.root.destroy()
        except Exception:
            pass


def _fallback_region(grab: win32.Grabber, screen: tuple[int, int]) -> tuple[int, int, int, int]:
    """Область кадра для аварийного скриншота: обычная детекция по рамке,
    а если нижняя линия рамки перекрыта панелью — по верхней и боковым линиям."""
    try:
        return detect_frame_region(grab, screen)
    except CaptureError:
        pass
    full = grab.rgb((0, 0, screen[0], screen[1])).astype(np.int16)
    red = (full[:, :, 0] > 150) & (full[:, :, 1] < 80) & (full[:, :, 2] < 80)
    cols = np.where(red.sum(axis=0) > 200)[0]
    rows = np.where(red.sum(axis=1) > 200)[0]
    if len(cols) < 2 or not len(rows):
        raise CaptureError("не найдена красная рамка кадра (Images Only включён?)")
    x1, x2 = int(cols.min()) + 1, int(cols.max())
    y1 = int(rows.min()) + 1
    border = red[:, int(cols.min())] | red[:, int(cols.max())]
    ys = np.where(border)[0]
    y2 = int(ys.max()) + 1 if len(ys) else int(rows.max()) + 1
    if x2 - x1 < 100 or y2 - y1 < 100:
        raise CaptureError(f"неверная область кадра для fallback ({x1}, {y1}, {x2}, {y2})")
    return (x1, y1, x2, y2)


def capture_clipboard(cfg: dict, code: str | None, out_dir,
                      frame_count: int | None, save_raw: bool, log,
                      description: str | None = None) -> dict:
    """Захват Images Only + Down, кадры из буфера обмена PACS.
    frame_count=N: ровно N кадров; None: идём до упора (последний кадр)."""
    cap = cfg["capture"]
    focus_click = tuple(cap.get("focus_click", [500, 500]))
    cap_max = int(cap.get("max_frames", 500))
    screen = tuple(cfg.get("window", {}).get("expected_size", [1280, 1024]))
    cols = int(cap.get("sheet_cols", 4))
    rows = int(cap.get("sheet_rows", 3))
    wait_s = float(cap.get("clipboard_wait_s", 0.32))
    out_dir = Path(out_dir) if out_dir is not None else None

    inp = win32.Input(cfg=cfg)
    grab = win32.Grabber()
    sink = ClipboardSink()
    t0 = time.perf_counter()
    clipboard_fallbacks = 0
    region: tuple[int, int, int, int] | None = None
    try:
        win32.focus_window(inp.hwnd, settle=0.3)
        inp.click(*focus_click, wait=0.25)
        inp.hotkey(VK_ALT, VK_F11)
        time.sleep(1.5)
        inp.click(*focus_click, wait=0.3)
        clear_clipboard()

        def refocus_viewer() -> None:
            _user32.SetForegroundWindow(inp.hwnd)
            time.sleep(0.12)

        def fetch(retries: int = 3) -> np.ndarray:
            """Ctrl+C в PACS + локальная вставка -> кадр. При отказе — скриншот."""
            nonlocal clipboard_fallbacks, region
            for attempt in range(retries):
                send_ctrl_c()
                time.sleep(wait_s + 0.05 * attempt)
                img = sink.trigger()
                refocus_viewer()
                if img is not None:
                    return img
            clipboard_fallbacks += 1
            if region is None:
                region = _fallback_region(grab, screen)
                log(f"clipboard fallback: region={region}")
            log("clipboard did not return an image; using screenshot fallback")
            return grab.rgb(region).copy()

        def _different(a: np.ndarray, b: np.ndarray) -> bool:
            return a.shape != b.shape or _changed(a, b)

        def _same(a: np.ndarray, b: np.ndarray) -> bool:
            return a.shape == b.shape and _identical(a, b)

        frames: list[np.ndarray] = [fetch()]
        waits: list[float] = []
        stalls = 0
        status = "ok"
        i = 1
        while frame_count is None or i < frame_count:
            if i >= cap_max:
                status = "max"
                break
            ts = time.perf_counter()
            inp.key(VK_DOWN)
            img = fetch()
            if not _different(frames[-1], img):
                # Шаг не изменил кадр: либо клавиша не дошла, либо это конец серии.
                stalls += 1
                inp.click(*focus_click, wait=0.2)
                inp.key(VK_DOWN)
                img = fetch()
                if not _different(frames[-1], img):
                    if frame_count is None:
                        status = "clamp"
                        log(f"last frame reached at {i - 1} (clamp)")
                    else:
                        status = f"stuck-at-{i}"
                        log(f"STUCK at frame {i} of {frame_count}")
                    break
            if frame_count is None and len(frames) > 1 and not _different(frames[0], img):
                status = "clamp"
                log(f"wrapped to first frame at {i}, not stored")
                break
            frames.append(img)
            i += 1
            waits.append(time.perf_counter() - ts)
            if (i - 1) % 10 == 0:
                avg = sum(waits) / len(waits)
                log(f"{i - 1} frames, avg {avg:.3f}s, total {time.perf_counter() - t0:.0f}s, stalls {stalls}")

        inp.hotkey(VK_ALT, VK_F11)
        time.sleep(1.0)

        # Страховка: хвостовые повторы (переход через конец / поздний кадр).
        trimmed = 0
        if frame_count is None:
            while len(frames) > 1 and _same(frames[-1], frames[-2]):
                frames.pop()
                trimmed += 1
            if trimmed:
                log(f"trimmed {trimmed} trailing duplicate(s)")

        bad = [j for j in range(1, len(frames)) if not _different(frames[j - 1], frames[j])]
        n = len(frames)
        elapsed = time.perf_counter() - t0

        # Обезличивание в памяти ДО любой записи на диск.
        anon_meta = anon.anonymize_frames_in_place(frames)
        if anon_meta["header_detection_fallback"]:
            log(f"WARNING: header not detected, blacked fallback top {anon_meta['header_blacked_px']} px")
        else:
            log(f"anonymized in memory: top {anon_meta['header_blacked_px']} px")

        fh, fw = frames[0].shape[:2]
        result = {
            "frames": n,
            "elapsed_s": round(elapsed, 2),
            "s_per_frame": round(elapsed / max(n, 1), 3),
            "stop": ("count" if frame_count else "clamp") if status == "ok" else status,
            "method": "clipboard",
            "frame_count": frame_count,
            "frame_size": [fw, fh],
            "stalls": stalls,
            "identical_pairs": bad,
            "trailing_trimmed": trimmed,
            "clipboard_fallbacks": clipboard_fallbacks,
            **anon_meta,
        }
        total_expect = f"/{frame_count}" if frame_count else ""
        log(f"TOTAL {n}{total_expect} frames in {elapsed:.1f}s = {elapsed / max(n, 1):.2f}s/frame, "
            f"status={status}, stalls={stalls}, clipboard_fallbacks={clipboard_fallbacks}")

        result["sheets"] = 0
        result["raw_saved"] = False
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            if save_raw:
                sheet_tools.save_raw(frames, out_dir / "raw")
                result["raw_saved"] = True
            save_sheets = bool(cfg.get("capture", {}).get("save_sheets", False))
            if save_sheets:
                sheet_paths = sheet_tools.build_sheets(frames, out_dir / "sheets", cols, rows)
                result["sheets"] = len(sheet_paths)
            meta = {
                "accession": code or "",
                "status": "captured",
                "method": "clipboard",
                "frames": n,
                "n_expected": frame_count,
                "elapsed_s": result["elapsed_s"],
                "s_per_frame": result["s_per_frame"],
                "stalls": stalls,
                "identical_pairs": bad,
                "frame_size": [fw, fh],
                "clipboard_fallbacks": clipboard_fallbacks,
                "sheets": result["sheets"],
                "raw_saved": result["raw_saved"],
                **anon_meta,
            }
            if description:
                meta["description"] = description
            paths.write_meta(out_dir, meta)
        return result
    finally:
        sink.close()
        clear_clipboard()
        grab.close()
