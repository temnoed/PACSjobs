"""Захват всей серии открытого в PACS исследования.

Использование:
    python capture/scripts/capture_study.py <КОД> [--max N] [--no-raw] [--out ПАПКА]

Скрипт ожидает, что исследование уже открыто в окне PACS viewer.
Данные пишутся в data_root/exams/<Description>/<КОД>/ (см. capture/config/config.json):
    raw/frame_NNN.png (обезличенные, по умолчанию), sheets/sheet_NN.png,
    meta.json
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.common.config import load_config  # noqa: E402
from engine.capture.series import capture_series  # noqa: E402
from engine.common import paths  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Захват серии открытого исследования")
    ap.add_argument("code", help="код исследования (Accession)")
    ap.add_argument("--count", type=int, default=None,
                    help="точное число кадров N из All In One #N (обязателен для down_images_only)")
    ap.add_argument("--max", type=int, default=None, help="предел числа кадров (для режима wrap)")
    ap.add_argument("--no-raw", action="store_true",
                    help="не сохранять отдельные кадры (по умолчанию сохраняются в raw/)")
    ap.add_argument("--raw", action="store_true",
                    help="устаревший флаг: raw-кадры сохраняются по умолчанию")
    ap.add_argument("--out", default=None, help="папка исследования (по умолчанию data_root/exams/<код>)")
    ap.add_argument("--config", default=None, help="путь к config.json")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    out_dir = Path(args.out) if args.out else paths.study_dir(cfg, args.code, create=True)

    def log(msg: str):
        print(msg, flush=True)

    res = capture_series(cfg, code=args.code, out_dir=out_dir, frame_count=args.count,
                         max_frames=args.max, save_raw=(not args.no_raw), log=log)
    log(f"sheets={res['sheets']} dir={out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
