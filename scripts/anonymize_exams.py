"""Обезличивание сохранённых кадров: закрасить чёрным верхнюю служебную зону.

Личные данные пациента (имя, идентификационный номер) стоят только в шапке
кадра, но расположение шапки зависит от аппарата УЗИ (GE LOGIQ, XCUBE70,
Siemens и др.), поэтому граница зоны определяется детекцией на кадрах
конкретного исследования, а не фиксированным процентом:

- на уменьшенной копии кадра считаем долю ярких пикселей по строкам;
- верхняя зона = первый кластер «текстовых» строк (разреженный яркий текст
  на тёмном фоне) в верхней части кадра с допустимыми разрывами между
  строками текста; ниже — небольшой запас;
- этот прямоугольник (на всю ширину) закрашивается чёрным на всех кадрах
  исследования; веер, шкала глубины и подписи ниже шапки не трогаются.

Режимы:
    python scripts/anonymize_exams.py --dry-run            # только показать границы
    python scripts/anonymize_exams.py --all --out-root DIR  # копии в DIR (тест)
    python scripts/anonymize_exams.py --all                 # перезаписать на месте
    python scripts/anonymize_exams.py <папка_исследования> ...

В режиме перезаписи также удаляется indicator_after.png (отладочный снимок
панели вьювера может содержать персональные данные).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.common import paths  # noqa: E402
from engine.common.config import load_config  # noqa: E402

SMALL_W = 320
SEARCH_FRAC = 0.35          # шапка ищется в верхних 35% кадра
TEXT_MIN = 0.002            # доля ярких пикселей в «текстовой» строке
TEXT_MAX = 0.12
GAP_FRAC = 0.02             # допустимый разрыв между строками шапки (от высоты)
MARGIN_FRAC = 0.012         # запас ниже последней строки шапки
FALLBACK_FRAC = 0.12        # если шапка не нашлась: чёрный верх на 12% кадра


def detect_header_bottom(gray: np.ndarray) -> int | None:
    """Нижняя граница шапки в пикселях исходного кадра (None — не нашлась)."""
    h_orig = gray.shape[0]
    small = np.asarray(
        Image.fromarray(gray).resize((SMALL_W, max(1, int(SMALL_W * h_orig / gray.shape[1]))))
    ).astype(np.float32)
    H = small.shape[0]
    bright = (small > 110).mean(axis=1)
    text_row = (bright > TEXT_MIN) & (bright < TEXT_MAX)
    limit = int(H * SEARCH_FRAC)
    gap_max = max(3, int(round(GAP_FRAC * H)))

    first = None
    for i in range(limit):
        if text_row[i]:
            # требуем ещё хотя бы одну текстовую строку рядом (не одиночная точка)
            window = text_row[i:i + max(3, H // 100)]
            if window.sum() >= 2:
                first = i
                break
    if first is None:
        return None

    last = first
    gap = 0
    for i in range(first + 1, limit):
        if text_row[i]:
            last = i
            gap = 0
        else:
            gap += 1
            if gap > gap_max:
                break
    if last - first < 2:
        return None
    bottom_small = last + 1 + int(round(MARGIN_FRAC * H))
    bottom = int(bottom_small * h_orig / H)
    if bottom <= 0 or bottom > int(h_orig * 0.40):
        return None
    return bottom


def detect_for_study(raw_dir: Path) -> tuple[int, bool]:
    """Граница шапки по первому/среднему/последнему кадрам (берём максимум)."""
    frames = sorted(raw_dir.glob("frame_*.png"))
    if not frames:
        raise FileNotFoundError(f"нет кадров в {raw_dir}")
    picks = [frames[0], frames[len(frames) // 2], frames[-1]]
    bottoms: list[int] = []
    height = 0
    for p in dict.fromkeys(picks):
        im = Image.open(p)
        height = im.size[1]
        gray = np.asarray(im.convert("L"))
        b = detect_header_bottom(gray)
        if b is not None:
            bottoms.append(b)
    if not bottoms:
        return int(height * FALLBACK_FRAC), True
    return max(bottoms), False


def anonymize_study(study_dir: Path, out_dir: Path | None, log) -> dict:
    """Закрасить шапку на всех кадрах. out_dir=None — перезапись на месте."""
    raw_dir = study_dir / "raw"
    bottom, fallback = detect_for_study(raw_dir)
    src_root = out_dir if out_dir is not None else study_dir
    dst_raw = src_root / "raw"
    dst_raw.mkdir(parents=True, exist_ok=True)

    frames = sorted(raw_dir.glob("frame_*.png"))
    for p in frames:
        arr = np.asarray(Image.open(p).convert("RGB")).copy()
        arr[:bottom, :, :] = 0
        Image.fromarray(arr).save(dst_raw / p.name)

    # indicator_after.png может показывать панель с персональными данными.
    indicator = study_dir / "indicator_after.png"
    if out_dir is None:
        if indicator.exists():
            indicator.unlink()
    elif indicator.exists():
        # в копии не переносим
        pass

    meta_path = src_root / "meta.json"
    meta: dict = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    meta["anonymized"] = True
    meta["header_blacked_px"] = bottom
    meta["header_detection_fallback"] = fallback
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    sheets = study_dir / "sheets"
    if sheets.exists() and any(sheets.glob("*.png")):
        log(f"  ВНИМАНИЕ: в {study_dir.name} есть sheets с шапками — пересоберите их после обезличивания")
    return {"frames": len(frames), "bottom_px": bottom, "fallback": fallback}


def find_studies(exams_root: Path) -> list[Path]:
    studies: list[Path] = []
    if not exams_root.exists():
        return studies
    for desc in sorted(p for p in exams_root.iterdir() if p.is_dir()):
        # exams/<Description>/<Accession>/raw или легаси exams/<Accession>/raw
        candidates = [desc] if (desc / "raw").is_dir() else \
            [s for s in sorted(desc.iterdir()) if s.is_dir() and (s / "raw").is_dir()]
        studies.extend(candidates)
    return sorted(studies)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Обезличивание кадров: закрасить верхнюю служебную зону")
    ap.add_argument("studies", nargs="*", help="папки исследований (по умолчанию — все в exams/)")
    ap.add_argument("--all", action="store_true", help="все исследования в exams/ (по умолчанию без аргументов — тоже все)")
    ap.add_argument("--dry-run", action="store_true", help="только показать найденные границы, ничего не писать")
    ap.add_argument("--out-root", default=None,
                    help="писать копии в зеркальную структуру под этим корнем (тест, оригиналы целы)")
    ap.add_argument("--config", default=None, help="путь к config.json")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    exams_root = Path(cfg["data_root"]) / "exams"

    def log(msg: str):
        print(msg, flush=True)

    if args.studies:
        studies = [Path(s) for s in args.studies]
    else:
        studies = find_studies(exams_root)
    if not studies:
        log(f"ABORT: не найдено исследований в {exams_root}")
        return 2

    out_root = Path(args.out_root) if args.out_root else None
    for study in studies:
        bottom, fallback = detect_for_study(study / "raw")
        with Image.open(sorted((study / "raw").glob("frame_*.png"))[0]) as im:
            h = im.size[1]
        rel = study.relative_to(exams_root) if study.is_relative_to(exams_root) else study
        note = " (fallback, шапка не распознана)" if fallback else ""
        log(f"{rel}: шапка до y={bottom} px ({bottom / h:.1%} высоты){note}")
        if args.dry_run:
            continue
        out_dir = (out_root / rel) if out_root else None
        res = anonymize_study(study, out_dir, log)
        dest = out_dir if out_dir else study
        log(f"  -> закрашено кадров: {res['frames']}, папка: {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
