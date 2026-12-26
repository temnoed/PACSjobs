"""Захват серии методом Images Only + стрелка вниз (основной метод).

Порядок проверен на практике:
1. Исследование открыто, Report Browser закрыт.
2. N = All In One #N (меню номера кадра).
3. Alt+F11 включает режим Images Only (без служебной панели вьювера).
4. Шаг вниз (Down) с ожиданием реальной смены изображения, пока не снято N кадров.
   Совпавший подряд кадр = ошибка перемотки: ждём отображения, не дедуплицируем.
5. Alt+F11 выключает режим; индекс последнего кадра проверяется по индикатору
   (сохраняется indicator_after.png).
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from ..common import paths, win32
from ..imaging import anonymize as anon
from ..imaging import sheets as sheet_tools

VK_ALT = 0x12
VK_F11 = 0x7A
VK_DOWN = 0x28


class CaptureError(RuntimeError):
    pass


def detect_frame_region(grab: win32.Grabber, screen: tuple[int, int] = (1280, 1024),
                        margin: int = 10) -> tuple[int, int, int, int]:
    """Внутренняя область красной рамки кадра (Images Only): (x1, y1, x2, y2)."""
    full = grab.rgb((0, 0, screen[0], screen[1])).astype(np.int16)
    red = (full[:, :, 0] > 150) & (full[:, :, 1] < 80) & (full[:, :, 2] < 80)
    rows = np.where(red.sum(axis=1) > 200)[0]
    cols = np.where(red.sum(axis=0) > 200)[0]
    if not len(rows) or not len(cols):
        raise CaptureError("не найдена красная рамка кадра (Images Only включён?)")
    region = (int(cols.min()) + margin, int(rows.min()) + margin,
              int(cols.max()) - margin, int(rows.max()) - margin)
    if region[2] - region[0] < 100 or region[3] - region[1] < 100:
        # Например, правую границу рамки перекрыла панель Report Browser.
        raise CaptureError(
            f"неверная область кадра {region} (рамка распознана частично; "
            "Report Browser закрыт?)")
    return region


def _changed(a: np.ndarray, b: np.ndarray, thr: int = 15, min_diff: int = 3000) -> bool:
    # min_diff высокое: шум удалённой сессии даёт сотни пикселей, реальная смена кадра — десятки тысяч.
    return int((np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > thr).sum()) >= min_diff


def _identical(a: np.ndarray, b: np.ndarray, max_changed_px: int = 2000) -> bool:
    """Почти один и тот же кадр (шум удалённой сессии, не реальная смена)."""
    d = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2)
    return int((d > 15).sum()) < max_changed_px


def _settle(grab: win32.Grabber, region, cur: np.ndarray,
            tries: int = 6, pause: float = 0.06) -> np.ndarray:
    """Дождаться стабильного кадра: два подряд почти одинаковых захвата."""
    for _ in range(tries):
        time.sleep(pause)
        nxt = grab.rgb(region)
        if not _changed(cur, nxt):
            return nxt
        cur = nxt
    return cur


def capture_down_images_only(cfg: dict, code: str | None, out_dir,
                             frame_count: int | None, save_raw: bool, log,
                             description: str | None = None) -> dict:
    """Захват Images Only + Down. frame_count=N: ровно N кадров.
    frame_count=None: идём до упора (последний кадр), число кадров = сколько снято."""
    cap = cfg["capture"]
    focus_click = tuple(cap.get("focus_click", [500, 500]))
    cap_max = int(cap.get("max_frames", 500))
    screen = tuple(cfg.get("window", {}).get("expected_size", [1280, 1024]))
    cols = int(cap.get("sheet_cols", 4))
    rows = int(cap.get("sheet_rows", 3))
    out_dir = Path(out_dir) if out_dir is not None else None

    inp = win32.Input(cfg=cfg)
    grab = win32.Grabber()
    t0 = time.perf_counter()
    try:
        win32.focus_window(inp.hwnd, settle=0.3)
        inp.click(*focus_click, wait=0.25)
        inp.hotkey(VK_ALT, VK_F11)
        time.sleep(1.5)
        region = detect_frame_region(grab, screen)
        log(f"images only, region={region}")
        inp.click((region[0] + region[2]) // 2, (region[1] + region[3]) // 2, wait=0.3)

        frames = [grab.rgb(region)]
        waits: list[float] = []
        stalls = 0
        status = "ok"
        i = 1
        while frame_count is None or i < frame_count:
            if i >= cap_max:
                status = "max"
                break
            ts = time.perf_counter()
            img = None
            inp.key(VK_DOWN)
            while time.perf_counter() - ts < 2.5:
                cur = grab.rgb(region)
                if _changed(frames[-1], cur):
                    img = _settle(grab, region, cur)
                    break
                time.sleep(0.012)
            if img is None:
                # Шаг не отобразился: повторяем нажатие, не дедуплицируем.
                stalls += 1
                inp.key(VK_DOWN)
                ts2 = time.perf_counter()
                while time.perf_counter() - ts2 < 4.0:
                    cur = grab.rgb(region)
                    if _changed(frames[-1], cur):
                        time.sleep(0.15)
                        img = grab.rgb(region)
                        break
                    time.sleep(0.02)
            if img is None:
                # Упор: Down на последнем кадре не меняет изображение.
                if frame_count is None:
                    status = "clamp"
                    log(f"last frame reached at {i - 1} (clamp)")
                else:
                    status = f"stuck-at-{i}"
                    log(f"STUCK at frame {i} of {frame_count}")
                break
            if frame_count is None and len(frames) > 1 and not _changed(frames[0], img):
                # Вернулись к первому кадру (переход через конец) - не сохраняем.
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
        time.sleep(1.2)

        # Страховка: хвостовые повторы (переход через конец / поздний кадр).
        trimmed = 0
        if frame_count is None:
            while len(frames) > 1 and _identical(frames[-1], frames[-2]):
                frames.pop()
                trimmed += 1
            if trimmed:
                log(f"trimmed {trimmed} trailing duplicate(s)")

        bad = [i for i in range(1, len(frames)) if not _changed(frames[i - 1], frames[i])]
        n = len(frames)
        elapsed = time.perf_counter() - t0

        # Обезличивание в памяти ДО любой записи на диск.
        anon_meta = anon.anonymize_frames_in_place(frames)
        if anon_meta["header_detection_fallback"]:
            log(f"WARNING: header not detected, blacked fallback top {anon_meta['header_blacked_px']} px")
        else:
            log(f"anonymized in memory: top {anon_meta['header_blacked_px']} px")

        result = {
            "frames": n,
            "elapsed_s": round(elapsed, 2),
            "s_per_frame": round(elapsed / max(n, 1), 3),
            "stop": ("count" if frame_count else "clamp") if status == "ok" else status,
            "method": "down_images_only",
            "frame_count": frame_count,
            "stalls": stalls,
            "identical_pairs": bad,
            "trailing_trimmed": trimmed,
            "region": list(region),
            **anon_meta,
        }
        total_expect = f"/{frame_count}" if frame_count else ""
        log(f"TOTAL {n}{total_expect} frames in {elapsed:.1f}s = {elapsed / max(n, 1):.2f}s/frame, "
            f"status={status}, stalls={stalls}")

        result["sheets"] = 0
        result["raw_saved"] = False
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            # По умолчанию сохраняем исходные кадры (raw) — они нужны для анализа.
            if save_raw:
                sheet_tools.save_raw(frames, out_dir / "raw")
                result["raw_saved"] = True
            # Sheets (контактные листы 4x3) — опционально, по умолчанию выключены.
            save_sheets = bool(cfg.get("capture", {}).get("save_sheets", False))
            if save_sheets:
                sheet_paths = sheet_tools.build_sheets(frames, out_dir / "sheets", cols, rows)
                result["sheets"] = len(sheet_paths)
            meta = {
                "accession": code or "",
                "status": "captured",
                "method": "down_images_only",
                "frames": n,
                "n_expected": frame_count,
                "elapsed_s": result["elapsed_s"],
                "s_per_frame": result["s_per_frame"],
                "stalls": stalls,
                "identical_pairs": bad,
                "region": list(region),
                "sheets": result["sheets"],
                "raw_saved": result["raw_saved"],
                **anon_meta,
            }
            if description:
                meta["description"] = description
            paths.write_meta(out_dir, meta)
        return result
    finally:
        grab.close()
