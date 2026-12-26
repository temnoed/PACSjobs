"""Обезличивание сохранённых кадров: закрасить чёрным верхнюю служебную зону.

Личные данные пациента (имя, идентификационный номер) стоят только в шапке
кадра, но расположение шапки зависит от аппарата УЗИ (GE LOGIQ, XCUBE70,
Siemens и др.), поэтому граница зоны определяется детекцией на кадрах
конкретного исследования, а не фиксированным процентом:

- на уменьшенной копии кадра считаем долю ярких пикселей по строкам;
- верхняя зона = первый кластер «текстовых» строк (яркий текст на тёмном
  фоне, от разреженного до плотного) в верхней части кадра с допустимыми
  разрывами между строками текста; ниже — небольшой запас;
- этот прямоугольник (на всю ширину) закрашивается чёрным на всех кадрах
  исследования; веер, шкала глубины и подписи ниже шапки не трогаются.

Режимы:
    python capture/scripts/anonymize_exams.py --dry-run            # только показать границы
    python capture/scripts/anonymize_exams.py --all --out-root DIR  # копии в DIR (тест)
    python capture/scripts/anonymize_exams.py --all                 # перезаписать на месте
    python capture/scripts/anonymize_exams.py <папка_исследования> ...

Уже обезличенные исследования (meta.json + реально нулевая верхняя полоса)
пропускаются, поэтому повторный запуск безопасен и не затирает контент.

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
from engine.imaging.anonymize import FALLBACK_FRAC, detect_header_bottom  # noqa: E402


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


def existing_anonymization(study_dir: Path) -> int | None:
    """Граница уже выполненного обезличивания (None — не обезличено).

    Проверяет meta.json и фактически нулевую верхнюю полосу на выборочных
    кадрах, чтобы повторный запуск не принял контент ниже шапки за шапку.
    """
    meta_path = study_dir / "meta.json"
    if not meta_path.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not meta.get("anonymized"):
        return None
    b = meta.get("header_blacked_px")
    if not isinstance(b, int) or b <= 0:
        return None
    frames = sorted((study_dir / "raw").glob("frame_*.png"))
    if not frames:
        return None
    for p in dict.fromkeys([frames[0], frames[len(frames) // 2], frames[-1]]):
        try:
            arr = np.asarray(Image.open(p).convert("RGB"))
        except Exception:
            return None
        if arr.shape[0] < b or int(arr[:b].max()) != 0:
            return None
    return b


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
        rel = study.relative_to(exams_root) if study.is_relative_to(exams_root) else study
        prev = existing_anonymization(study)
        if prev is not None:
            log(f"{rel}: уже обезличено (шапка до y={prev} px) — пропуск")
            continue
        bottom, fallback = detect_for_study(study / "raw")
        with Image.open(sorted((study / "raw").glob("frame_*.png"))[0]) as im:
            h = im.size[1]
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
