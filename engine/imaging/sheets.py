"""Контактные листы 4x3 из кадров в памяти."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from ..common.win32 import to_pil


def build_sheets(frames: list, out_dir: Path, cols: int = 4, rows: int = 3,
                 tile_width: int = 480) -> list[Path]:
    """frames: список numpy RGB (H,W,3) или PIL.Image. Сохраняет sheet_01.png ..."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not frames:
        return []
    first = frames[0] if isinstance(frames[0], Image.Image) else to_pil(frames[0])
    cw, ch = first.size
    tile_h = int(round(tile_width * ch / cw))
    per = cols * rows
    paths: list[Path] = []
    for s in range(0, len(frames), per):
        chunk = frames[s:s + per]
        sheet = Image.new("RGB", (cols * tile_width, rows * tile_h), (0, 0, 0))
        dr = ImageDraw.Draw(sheet)
        for k, fr in enumerate(chunk):
            im = fr if isinstance(fr, Image.Image) else to_pil(fr)
            r, c = divmod(k, cols)
            sheet.paste(im.convert("RGB").resize((tile_width, tile_h), Image.LANCZOS),
                        (c * tile_width, r * tile_h))
            dr.rectangle([c * tile_width, r * tile_h, c * tile_width + 70, r * tile_h + 18],
                         fill=(0, 0, 0))
            dr.text((c * tile_width + 4, r * tile_h + 3), f"#{s + k + 1}", fill=(255, 255, 0))
        p = out_dir / f"sheet_{len(paths) + 1:02d}.png"
        sheet.save(p)
        paths.append(p)
    return paths


def save_raw(frames: list, raw_dir: Path, start: int = 1) -> list[Path]:
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, fr in enumerate(frames, start):
        im = fr if isinstance(fr, Image.Image) else to_pil(fr)
        p = raw_dir / f"frame_{i:03d}.png"
        im.save(p)
        paths.append(p)
    return paths
