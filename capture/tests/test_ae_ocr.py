"""Синтетические тесты разбора колонок Archive Explorer (без данных пациентов).

Запуск: python -m unittest discover -s capture/tests -p "test_*.py"
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.capture_batch import extract_study_info_from_words  # noqa: E402


def _word(text: str, x: int, cy_abs: int, w: int = 50, h: int = 12, y0: int = 250) -> dict:
    return {"text": text, "x": x, "y": cy_abs - y0 - h // 2, "w": w, "h": h}


class ArchiveExplorerOcrTests(unittest.TestCase):
    def test_filter_row_does_not_shift_description_bounds(self):
        # Синтетический сценарий: под заголовком 'Description' (cy=300) есть
        # строка фильтра 'thyroid' (cy=332), а левее — текст боковой панели.
        words = [
            _word("Header", 29, 266, w=40),
            _word("SIDEBAR", 113, 320, w=80),
            _word("thyroid", 384, 332, w=50),
            _word("Description", 390, 300, w=82),
            _word("Birth", 519, 298, w=33),
            _word("Date", 559, 299, w=35),
            _word("Accession", 921, 299, w=74),
            _word("Date", 1128, 299, w=35),
            # Две строки данных (синтетические коды).
            _word("Thyroid", 384, 369, w=54),
            _word("SYN123456", 921, 369, w=90),
            _word("Thyroid", 384, 401, w=54),
            _word("SYN654321", 921, 401, w=90),
        ]
        res = extract_study_info_from_words(words, [368, 401], y0=250, image_width=1280)
        self.assertEqual(
            res,
            [
                {"accession": "SYN123456", "description": "Thyroid"},
                {"accession": "SYN654321", "description": "Thyroid"},
            ],
        )

    def test_missing_description_header_returns_none(self):
        words = [
            _word("Descri...", 390, 300, w=60),
            _word("Accession", 888, 299, w=74),
            _word("Thyroid", 384, 369, w=54),
            _word("SYN123456", 888, 369, w=90),
        ]
        res = extract_study_info_from_words(words, [368], y0=250, image_width=1280)
        self.assertEqual(res, [{"accession": None, "description": None}])


if __name__ == "__main__":
    unittest.main()
