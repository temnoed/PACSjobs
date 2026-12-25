"""Захват всей серии текущего открытого исследования в память.

Основной метод (см. images_only.py): Images Only + шаг стрелкой вниз до N
кадров, где N = All In One #N.

Запасной метод (этот модуль): шаг Right с остановкой по индикатору серии,
когда индикатор совпал с уже виденным. Кадры несутся в RAM; на диск пишутся
только контактные листы 4x3 (и, по желанию, raw-кадры).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from ..common import paths, win32
from ..imaging import sheets as sheet_tools
from . import indicator as ind_tools

VK_KEYS = {
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
}


class CaptureError(RuntimeError):
    pass


def _luminance(grab: win32.Grabber, x: int, y: int) -> float:
    arr = grab.rgb((x, y, x + 1, y + 1))
    return float(arr[0, 0].mean())


def _dismiss_popup(cfg: dict, inp: win32.Input, grab: win32.Grabber, log) -> None:
    pop = cfg.get("popup", {})
    if not pop.get("enabled", False):
        return
    probe = tuple(pop.get("probe", [700, 600]))
    if _luminance(grab, *probe) > pop.get("lum_threshold", 140):
        inp.click(*pop.get("close", [1171, 173]), wait=1.2)
        log("popup closed")


def _wait_change(grab, ind_crop, prev, timeout=1.6, interval=0.008):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        cur = grab.rgb(ind_crop)
        if ind_tools.changed(prev, cur):
            return cur
        time.sleep(interval)
    return None


def _step(inp, grab, ind_crop, prev, vk, focus_click, log, label):
    """Нажать стрелку и дождаться смены индикатора; ретрай без двойного шага."""
    inp.key(vk)
    cur = _wait_change(grab, ind_crop, prev, timeout=2.0)
    if cur is not None:
        return cur
    # Клавиша могла сработать, но мы не увидели смену вовремя.
    cur = grab.rgb(ind_crop)
    if ind_tools.changed(prev, cur):
        return cur
    inp.click(*focus_click, wait=0.2)
    cur = grab.rgb(ind_crop)
    if ind_tools.changed(prev, cur):
        return cur
    inp.key(vk)
    cur = _wait_change(grab, ind_crop, prev, timeout=2.0)
    if cur is not None:
        return cur
    cur = grab.rgb(ind_crop)
    if ind_tools.changed(prev, cur):
        return cur
    raise CaptureError(f"индикатор не изменился после {label}")


def _stable_frame(grab, fan_crop, settle_ms=70, thr=25, max_diff=60, tries=4):
    prev = grab.rgb(fan_crop)
    for _ in range(tries):
        time.sleep(settle_ms / 1000.0)
        cur = grab.rgb(fan_crop)
        if ind_tools.pixel_diff_count(prev, cur, thr) < max_diff:
            return cur
        prev = cur
    return prev


def capture_series(cfg: dict, code: str | None = None, out_dir: str | os.PathLike | None = None,
                   max_frames: int | None = None, frame_count: int | None = None,
                   save_raw: bool = False, log=print, description: str | None = None) -> dict:
    """Захват серии методом из config: capture.method ("clipboard" по умолчанию)."""
    method = str(cfg.get("capture", {}).get("method", "clipboard")).lower()
    if method == "clipboard":
        from .clipboard import capture_clipboard
        return capture_clipboard(cfg, code, out_dir, frame_count, save_raw, log,
                                 description=description)
    if method == "down_images_only":
        from .images_only import capture_down_images_only
        return capture_down_images_only(cfg, code, out_dir, frame_count, save_raw, log,
                                        description=description)
    if method != "step_wrap":
        raise ValueError(f"неизвестный метод захвата: {method}")
    return capture_step_wrap(cfg, code=code, out_dir=out_dir, max_frames=max_frames,
                             frame_count=frame_count, save_raw=save_raw, log=log)


def capture_step_wrap(cfg: dict, code: str | None = None, out_dir: str | os.PathLike | None = None,
                      max_frames: int | None = None, frame_count: int | None = None,
                      save_raw: bool = False, log=print) -> dict:
    """Запасной метод: шаг Right, стоп по wrap. Если задан frame_count — ровно N кадров."""
    cap = cfg["capture"]
    fan_crop = tuple(cap["fan_crop"])
    ind_crop = tuple(cap["indicator_crop"])
    settle_ms = int(cap.get("settle_ms", 70))
    max_frames = int(max_frames or cap.get("max_frames", 400))
    focus_click = tuple(cap.get("focus_click", [500, 500]))
    cols = int(cap.get("sheet_cols", 4))
    rows = int(cap.get("sheet_rows", 3))
    step_name = str(cap.get("step_key", "right")).lower()
    if step_name not in VK_KEYS:
        raise ValueError(f"unknown step_key: {step_name}")
    vk = VK_KEYS[step_name]

    if out_dir is None and code:
        out_dir = paths.study_dir(cfg, code, create=True)
    out_dir = Path(out_dir) if out_dir is not None else None

    inp = win32.Input(cfg=cfg)
    grab = win32.Grabber()
    t0 = time.perf_counter()
    try:
        win32.focus_window(inp.hwnd, settle=0.3)
        _dismiss_popup(cfg, inp, grab, log)
        inp.click(*focus_click, wait=0.25)

        ind0 = grab.rgb(ind_crop)
        frames = [_stable_frame(grab, fan_crop, settle_ms)]
        inds = [ind0]
        stop = "max"
        dup_index = None
        wrap_by = None
        times = []

        target = frame_count if frame_count and frame_count > 0 else max_frames
        for _ in range(target - 1):
            ft = time.perf_counter()
            new_ind = _step(inp, grab, ind_crop, inds[-1], vk, focus_click, log, step_name)
            img = _stable_frame(grab, fan_crop, settle_ms)

            if not frame_count:
                k = ind_tools.match_seen(new_ind, inds)
                wrap_by = "indicator"
                if k is None:
                    for i, old in enumerate(frames):
                        if i > len(frames) - 5:
                            continue
                        if ind_tools.pixel_diff_count(old, img, thr=30) < 300:
                            k = i
                            wrap_by = "image"
                            break
                elif k > len(frames) - 5:
                    # Совпадение индикатора с недавним кадром — вероятный глитч, не wrap.
                    k = None
                if k is not None:
                    stop = "wrap"
                    dup_index = k
                    log(f"wrap detected by {wrap_by} at index {k}, total={len(frames)}")
                    break
            frames.append(img)
            inds.append(new_ind)
            times.append(time.perf_counter() - ft)
            if len(frames) % 20 == 0:
                avg = sum(times) / len(times)
                log(f"{len(frames)} frames, avg {avg:.2f}s/frame, total {time.perf_counter() - t0:.0f}s")
        else:
            if frame_count:
                stop = "count"

        if stop == "wrap" and dup_index is not None:
            m = len(inds)          # позиция дубликата
            cycle_len = m - dup_index
            frames = frames[dup_index:dup_index + cycle_len]
            inds = inds[dup_index:dup_index + cycle_len]

        # Дедуп по изображению: индикатор иногда даёт ложный пропуск совпадения.
        deduped_frames = []
        deduped_inds = []
        removed = 0
        for fr, ind in zip(frames, inds):
            if any(ind_tools.pixel_diff_count(fr, kept, thr=30) < 300 for kept in deduped_frames):
                removed += 1
                continue
            deduped_frames.append(fr)
            deduped_inds.append(ind)
        if removed:
            log(f"dedup: removed {removed} duplicate frames")
        frames, inds = deduped_frames, deduped_inds

        n = len(frames)
        elapsed = time.perf_counter() - t0
        result = {
            "frames": n,
            "elapsed_s": round(elapsed, 2),
            "s_per_frame": round(elapsed / max(n, 1), 3),
            "stop": stop,
            "step_key": step_name,
            "frame_count": frame_count,
            "rotated_start": dup_index if stop == "wrap" else None,
            "wrap_by": wrap_by if stop == "wrap" else None,
            "duplicates_removed": removed,
        }
        log(f"TOTAL {n} frames in {elapsed:.1f}s = {elapsed / max(n, 1):.2f}s/frame, stop={stop}")

        result["sheets"] = 0
        if out_dir is not None:
            out_dir = Path(out_dir)
            sheet_paths = sheet_tools.build_sheets(frames, out_dir / "sheets", cols, rows)
            result["sheets"] = len(sheet_paths)
            if save_raw:
                sheet_tools.save_raw(frames, out_dir / "raw")
            meta_fields = {
                "accession": code or "",
                "status": "captured",
                "frames": n,
                "elapsed_s": result["elapsed_s"],
                "s_per_frame": result["s_per_frame"],
                "stop": stop,
                "step_key": step_name,
                "frame_count": result["frame_count"],
                "rotated_start": result["rotated_start"],
                "wrap_by": result["wrap_by"],
                "duplicates_removed": result["duplicates_removed"],
                "sheets": result["sheets"],
            }
            paths.write_meta(out_dir, meta_fields)
        return result
    finally:
        grab.close()
