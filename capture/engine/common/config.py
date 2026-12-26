"""Загрузка конфигурации движка.

Порядок поиска файла конфигурации:
1. путь из аргумента или переменной PACS_CONFIG;
2. capture/config/config.json рядом с движком (корень capture/);
3. capture/config/config.example.json (значения по умолчанию).
Переменная PACS_DATA_ROOT переопределяет data_root из конфига.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_config(path: str | os.PathLike | None = None) -> dict:
    if path is None:
        path = os.environ.get("PACS_CONFIG")
    candidates = []
    if path:
        candidates.append(Path(path))
    candidates.append(ROOT / "config" / "config.json")
    candidates.append(ROOT / "config" / "config.example.json")
    for p in candidates:
        if p.exists():
            cfg = json.loads(p.read_text(encoding="utf-8"))
            break
    else:
        raise FileNotFoundError("config.json / config.example.json не найдены")
    if os.environ.get("PACS_DATA_ROOT"):
        cfg["data_root"] = os.environ["PACS_DATA_ROOT"]
    return cfg
