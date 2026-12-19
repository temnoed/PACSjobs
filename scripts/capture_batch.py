"""Пакетный захват всех исследований, которые сейчас в окне Archive Explorer.

Использование:
    python scripts/capture_batch.py [ACC1 ACC2 ...] [--out-root ПАПКА] [--raw]

Для каждой строки списка исследований по порядку:
    Load -> Ctrl+R (закрыть Report Browser) -> Alt+F11 (Images Only)
    -> шаг Down до последнего кадра (упор) -> Alt+F11 обратно -> Ctrl+3.

Accession-коды (необязательно) задают имена папок по порядку строк.
Без них папки называются row_01, row_02...
"""
from __future__ import annotations

import argparse
import datetime as _dt
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.common import win32  # noqa: E402
from engine.common.config import load_config  # noqa: E402
from engine.capture.images_only import capture_down_images_only  # noqa: E402

VK_RETURN = 0x0D
VK_DOWN = 0x28
VK_CONTROL = 0x11
VK_R = 0x52
VK_3 = 0x33


def detect_study_rows(grab: win32.Grabber, x_range=(380, 1200), y_range=(335, 640),
                      min_std=12.0, min_h=8, max_h=45) -> list[int]:
    """Центры строк таблицы исследований: полосы с высоким разбросом пикселей (текст)."""
    region = grab.rgb((x_range[0], y_range[0], x_range[1], y_range[1])).astype(np.float32)
    std = region.mean(axis=2).std(axis=1)
    rows: list[int] = []
    start = None
    for i, v in enumerate(std):
        if v > min_std and start is None:
            start = i
        elif v <= min_std and start is not None:
            h = i - start
            if min_h <= h <= max_h:
                rows.append(y_range[0] + start + h // 2)
            start = None
    if start is not None:
        h = len(std) - start
        if min_h <= h <= max_h:
            rows.append(y_range[0] + start + h // 2)
    return rows


def wait_viewer(grab: win32.Grabber, timeout: float = 25.0) -> bool:
    """Ждём красную рамку кадра во вьювере."""
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        full = grab.rgb((0, 0, 1280, 1024)).astype(np.int16)
        red = (full[:, :, 0] > 150) & (full[:, :, 1] < 80) & (full[:, :, 2] < 80)
        rows = np.where(red.sum(axis=1) > 500)[0]
        if len(rows) and rows.max() - rows.min() > 400:
            return True
        time.sleep(0.5)
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Пакетный захват исследований из окна Archive Explorer")
    ap.add_argument("accessions", nargs="*", help="Accession-коды по порядку строк (необязательно)")
    ap.add_argument("--out-root", default=None,
                    help="корень для папок захвата (по умолчанию data_root/exams)")
    ap.add_argument("--raw", action="store_true", help="сохранять отдельные кадры")
    ap.add_argument("--config", default=None, help="путь к config.json")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    out_root = Path(args.out_root) if args.out_root else Path(cfg["data_root"]) / "exams"
    out_root.mkdir(parents=True, exist_ok=True)

    def log(msg: str):
        print(msg, flush=True)

    inp = win32.Input(cfg=cfg)
    grab = win32.Grabber()
    ts = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    results = []
    try:
        win32.focus_window(inp.hwnd, settle=0.4)
        rows = detect_study_rows(grab)
        if not rows:
            log("ABORT: в окне не найдено строк исследований (открой Archive Explorer со списком)")
            return 2
        log(f"найдено исследований: {len(rows)} ({rows})")
        ae_shot = grab.rgb((0, 250, 1280, 620))
        from PIL import Image
        index_dir = Path(cfg["data_root"]) / "_index"
        index_dir.mkdir(parents=True, exist_ok=True)
        Image.fromarray(ae_shot).save(index_dir / f"batch_{ts}_ae.png")

        for k, y in enumerate(rows):
            name = args.accessions[k] if k < len(args.accessions) else f"row_{k + 1:02d}"
            log(f"--- исследование {k + 1}/{len(rows)}: строка y={y}, папка {name}")
            inp.click(500, y, button="right", wait=0.8)
            inp.key(VK_DOWN); time.sleep(0.25)
            inp.key(VK_DOWN); time.sleep(0.25)
            inp.key(VK_RETURN)
            if not wait_viewer(grab):
                log("ABORT: вьювер не открылся")
                break
            time.sleep(1.0)
            inp.click(640, 500, wait=0.3)
            inp.hotkey(VK_CONTROL, VK_R)  # закрыть Report Browser
            time.sleep(1.2)
            out_dir = out_root / name
            res = capture_down_images_only(cfg, name, out_dir, None, args.raw, log)
            results.append({"name": name, **{k2: res[k2] for k2 in
                                            ("frames", "elapsed_s", "stalls", "identical_pairs", "stop")}})
            inp.click(640, 500, wait=0.5)
            inp.hotkey(VK_CONTROL, VK_3)  # закрыть исследование
            time.sleep(3.0)
            if not detect_study_rows(grab):
                log("ABORT: окно списка исследований не вернулось")
                break
    finally:
        grab.close()

    log("ИТОГО:")
    for r in results:
        log(f"  {r['name']}: {r['frames']} кадров, {r['elapsed_s']} с, "
            f"сбоев {r['stalls']}, повторов {len(r['identical_pairs'])}, стоп {r['stop']}")
    log(f"папки: {out_root}")
    return 0 if len(results) == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
