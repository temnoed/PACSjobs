"""Синтетические тесты детектора шапки и идемпотентности обезличивания.

Без данных пациентов: кадры генерируются в памяти / во временной папке.
Запуск: python -m unittest discover -s capture/tests -p "test_*.py"
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.imaging.anonymize import (  # noqa: E402
    FALLBACK_FRAC,
    TEXT_MAX,
    anonymize_frames_in_place,
    detect_header_bottom,
)
from scripts.anonymize_exams import existing_anonymization  # noqa: E402

H, W = 876, 1056


def make_clipboard_like_frame() -> np.ndarray:
    """Синтетический кадр с профилем строк как у clipboard-кадра 1056×876.

    Шапка: разреженные строки, левый блок, плотные жирные строки (~22%),
    ниже — пустой промежуток, затем подпись области и яркая линия контента.
    """
    rng = np.random.default_rng(7)
    fr = np.zeros((H, W, 3), dtype=np.uint8)
    for y in range(59, 72):
        for x in range(522, 1040, 60):
            fr[y, x:x + 22] = 220
    for y in range(72, 83):
        for x in range(9, 122, 9):
            fr[y, x:x + 5] = 210
    for y in range(83, 87):
        for x in range(9, 1040, 18):
            fr[y, x:x + 4] = 235
    for y in range(87, 96):
        for x in range(163, 1040, 55):
            fr[y, x:x + 10] = 225
    for y in range(116, 134):
        for x in range(183, 285, 8):
            fr[y, x:x + 4] = 200
    fr[130:134, 18:1038] = 240
    fr[136:840, 20:1036] = rng.integers(0, 230, (704, 1016, 1), dtype=np.uint8)
    return fr


class AnonymizeTests(unittest.TestCase):
    def test_dense_header_detected_and_fully_blacked(self):
        fr = make_clipboard_like_frame()
        gray = np.asarray(Image.fromarray(fr).convert("L"))
        dense_frac = float((gray[84] > 110).mean())
        self.assertLess(dense_frac, TEXT_MAX)
        self.assertGreater(dense_frac, 0.12)  # старый порог 0.12 терял такие строки

        b = detect_header_bottom(gray)
        self.assertIsNotNone(b)
        self.assertGreaterEqual(b, 96)   # весь текст шапки (до y=95) закрыт
        self.assertLessEqual(b, 114)     # контент с ~y=116 не затронут

        frames = [fr.copy(), fr.copy(), fr.copy()]
        below = frames[0][b:].copy()
        meta = anonymize_frames_in_place(frames)
        self.assertTrue(meta["anonymized"])
        self.assertFalse(meta["header_detection_fallback"])
        self.assertEqual(meta["header_blacked_px"], b)
        for f in frames:
            self.assertEqual(int(f[:b].max()), 0)
        self.assertTrue(np.array_equal(frames[0][b:], below))
        self.assertGreater(int(frames[0][116:129, 183:289].max()), 0)

    def test_blank_frame_falls_back_to_top_12_percent(self):
        blank = np.zeros((H, W, 3), dtype=np.uint8)
        meta = anonymize_frames_in_place([blank.copy()])
        self.assertTrue(meta["header_detection_fallback"])
        self.assertEqual(meta["header_blacked_px"], int(H * FALLBACK_FRAC))

    def test_existing_anonymization_is_idempotent(self):
        fr = make_clipboard_like_frame()
        gray = np.asarray(Image.fromarray(fr).convert("L"))
        b = detect_header_bottom(gray)
        self.assertIsNotNone(b)
        fr[:b] = 0
        with tempfile.TemporaryDirectory() as td:
            study = Path(td)
            raw = study / "raw"
            raw.mkdir()
            Image.fromarray(fr).save(raw / "frame_001.png")
            Image.fromarray(fr).save(raw / "frame_002.png")
            meta = {
                "anonymized": True,
                "header_blacked_px": int(b),
                "header_detection_fallback": False,
            }
            (study / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
            self.assertEqual(existing_anonymization(study), int(b))

            # Если верхняя полоса не нулевая, доверять мета нельзя.
            dirty = fr.copy()
            dirty[0, 0, 0] = 10
            Image.fromarray(dirty).save(raw / "frame_001.png")
            self.assertIsNone(existing_anonymization(study))


if __name__ == "__main__":
    unittest.main()
