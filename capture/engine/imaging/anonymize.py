"""Обезличивание кадров в памяти: закрасить чёрным верхнюю служебную зону.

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

Используется и при захвате (до записи на диск), и пост-скриптом
capture/scripts/anonymize_exams.py для уже сохранённых исследований.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np
from PIL import Image

SMALL_W = 320
SEARCH_FRAC = 0.35          # шапка ищется в верхних 35% кадра
TEXT_MIN = 0.002            # доля ярких пикселей в «текстовой» строке
TEXT_MAX = 0.35             # плотные/жирные строки шапки тоже считаются текстом
GAP_FRAC = 0.02             # допустимый разрыв между строками шапки (от высоты)
MARGIN_FRAC = 0.012         # запас ниже последней строки шапки
FALLBACK_FRAC = 0.12        # если шапка не нашлась: чёрный верх на 12% кадра


def _gray(frame) -> np.ndarray:
    """Кадр (numpy RGB/L или PIL.Image) -> двумерный uint8 grayscale."""
    if isinstance(frame, Image.Image):
        return np.asarray(frame.convert("L"))
    arr = np.asarray(frame)
    if arr.ndim == 2:
        return arr
    return np.asarray(Image.fromarray(arr).convert("L"))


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


def detect_header_for_frames(frames: Sequence) -> tuple[int, bool]:
    """Граница шапки по первому/среднему/последнему кадру (берём максимум).

    Возвращает (bottom_px, fallback). fallback=True — шапка не распознана,
    применён фиксированный верх FALLBACK_FRAC.
    """
    if not frames:
        return 0, False
    idxs = sorted(set([0, len(frames) // 2, len(frames) - 1]))
    bottoms: list[int] = []
    height = 0
    for idx in idxs:
        gray = _gray(frames[idx])
        height = gray.shape[0]
        b = detect_header_bottom(gray)
        if b is not None:
            bottoms.append(b)
    if not bottoms:
        return int(height * FALLBACK_FRAC), True
    return max(bottoms), False


def anonymize_frames_in_place(frames: Sequence) -> dict:
    """Закрасить чёрным шапку на всех numpy-кадрах (RGB или L). Возвращает мета-поля."""
    if not frames:
        return {"anonymized": True, "header_blacked_px": 0, "header_detection_fallback": False}
    bottom, fallback = detect_header_for_frames(frames)
    for fr in frames:
        fr[:bottom] = 0
    return {
        "anonymized": True,
        "header_blacked_px": int(bottom),
        "header_detection_fallback": bool(fallback),
    }
