"""Сравнение изображений индикатора серии `<x.y - N>`.

Индикатор в левом верхнем углу кадра: меняется только при смене кадра.
Сравниваем по числу пикселей, отличающихся больше порога, а не по средней
разнице и не по хешу.
"""
from __future__ import annotations

import numpy as np


def pixel_diff_count(a: np.ndarray, b: np.ndarray, thr: int = 40) -> int:
    if a.shape != b.shape:
        return 10 ** 9
    return int((np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > thr).sum())


def same_indicator(a: np.ndarray, b: np.ndarray, thr: int = 40, max_diff: int = 3) -> bool:
    return pixel_diff_count(a, b, thr) <= max_diff


def changed(a: np.ndarray, b: np.ndarray, min_diff: int = 12, thr: int = 40) -> bool:
    """Индикатор заметно изменился (цифра/текст)."""
    return pixel_diff_count(a, b, thr) >= min_diff


def match_seen(cur: np.ndarray, seen: list[np.ndarray], thr: int = 40, max_diff: int = 3):
    for i, old in enumerate(seen):
        if same_indicator(old, cur, thr, max_diff):
            return i
    return None
