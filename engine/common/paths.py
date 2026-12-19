"""Пути к данным. Всё, что относится к исследованиям, живёт только в data_root."""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path

CODE_RE = re.compile(r"^[A-Za-z0-9_-]{4,40}$")
SUBDIRS = ("raw", "sheets", "measurements", "review", "output")


def data_root(cfg: dict) -> Path:
    return Path(cfg["data_root"])


def study_dir(cfg: dict, code: str, create: bool = False) -> Path:
    if not CODE_RE.match(code):
        raise ValueError(f"недопустимый код исследования: {code!r}")
    d = data_root(cfg) / "exams" / code
    if create:
        for sub in SUBDIRS:
            (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def now_iso() -> str:
    return _dt.datetime.now().replace(microsecond=0).isoformat()


def write_meta(out_dir: Path, fields: dict) -> dict:
    """Пишет meta.json в указанную папку исследования, сохраняя created."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / "meta.json"
    meta = {}
    if p.exists():
        meta = json.loads(p.read_text(encoding="utf-8"))
    meta.setdefault("created", now_iso())
    meta.update(fields)
    meta["updated"] = now_iso()
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def update_meta(cfg: dict, code: str, **fields) -> dict:
    """Читает meta.json, обновляет поля, записывает обратно. Возвращает новый словарь."""
    d = study_dir(cfg, code, create=True)
    p = d / "meta.json"
    meta = {}
    if p.exists():
        meta = json.loads(p.read_text(encoding="utf-8"))
    meta.setdefault("accession", code)
    meta.setdefault("created", now_iso())
    meta.update(fields)
    meta["updated"] = now_iso()
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta
