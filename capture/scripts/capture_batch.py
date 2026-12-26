"""Пакетный захват всех исследований, которые сейчас в окне Archive Explorer.

Использование:
    python capture/scripts/capture_batch.py [--out-root ПАПКА] [--no-raw]

Захват всей серии — основной метод clipboard (см. capture/engine/capture/clipboard.py):
кадры из буфера обмена PACS копятся в RAM и обезличиваются в памяти до записи.

Для каждой строки списка исследований по порядку:
    Load -> Ctrl+R (закрыть Report Browser) -> Alt+F11 (Images Only)
    -> шаг Down до последнего кадра (упор) -> Alt+F11 обратно -> Ctrl+3.

Папки: exams/<Description>/<Accession>/ — оба значения читаются через
Windows OCR из одноимённых столбцов таблицы AE (столбцы ищутся по заголовкам
на экране, их взаимное расположение не важно). Если Accession или
Description для какой-то строки не прочитались — стоп до начала захвата.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.common import paths, win32  # noqa: E402
from engine.common.config import load_config  # noqa: E402
from engine.capture.series import capture_series  # noqa: E402

VK_RETURN = 0x0D
VK_DOWN = 0x28
VK_CONTROL = 0x11
VK_R = 0x52
VK_3 = 0x33

ACC_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{5,39}$")


def detect_study_rows(grab: win32.Grabber, x_range=(380, 1200), y_range=(335, 640),
                      min_h=8, max_h=50) -> list[int]:
    """Центры строк таблицы исследований: полосы с высоким разбросом пикселей (текст)."""
    shot = grab.rgb((0, 0, 1280, 1024)).astype(np.float32)
    region = shot[y_range[0]:y_range[1], x_range[0]:x_range[1]]
    if region.size == 0:
        return []
    gray = region.mean(axis=2)
    std = gray.std(axis=1)
    thr = float(np.percentile(std, 70))
    if thr < 15:
        thr = 15.0
    above = np.where(std > thr)[0]
    if len(above) == 0:
        return []
    groups: list[tuple[int, int]] = []
    start = int(above[0])
    for i in range(1, len(above)):
        if int(above[i]) - int(above[i - 1]) > 2:
            groups.append((start, int(above[i - 1])))
            start = int(above[i])
    groups.append((start, int(above[-1])))
    rows: list[int] = []
    for s, e in groups:
        h = e - s + 1
        if min_h <= h <= max_h:
            rows.append(y_range[0] + s + h // 2)
    return sorted(rows)


def wait_viewer(grab: win32.Grabber, timeout: float = 25.0) -> bool:
    """Ждём красную рамку кадра во вьювере."""
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        full = grab.rgb((0, 0, 1280, 1024)).astype(np.int16)
        red = (full[:, :, 0] > 150) & (full[:, :, 1] < 80) & (full[:, :, 2] < 80)
        rows = np.where(red.sum(axis=1) > 500)[0]
        if len(rows) and rows.max() - rows.min() > 400:
            return True
        time.sleep(0.5)
    return False


def _ocr_words(img_array: np.ndarray) -> list[dict]:
    """OCR через Windows.Media.Ocr (PowerShell). Возвращает слова с bbox."""
    tmp_dir = Path(os.environ.get("TEMP", r"C:\Users\docto\AppData\Local\Temp")) / "opencode"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_img = tmp_dir / "_ae_ocr.png"
    tmp_ps = tmp_dir / "_ae_ocr.ps1"
    from PIL import Image
    Image.fromarray(img_array).save(tmp_img)
    ps = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Foundation, ContentType = WindowsRuntime]
function Await($WinRtTask, $ResultType) {
  $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
  $netTask = $asTask.Invoke($null, @($WinRtTask))
  $netTask.Wait(-1) | Out-Null
  $netTask.Result
}
$path = '""" + str(tmp_img).replace("'", "''") + r"""'
$storageFile = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
$stream = Await ($storageFile.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
# AE columns (Accession/Description) are English: prefer en-US so e.g. "Knee"
# is not misread by a Cyrillic-biased profile engine. Fallback: user profile.
$engine = $null
foreach ($tag in @('en-US', 'en-GB')) {
  try { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($tag)) } catch {}
  if ($null -ne $engine) { break }
}
if ($null -eq $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
foreach ($line in $result.Lines) {
  foreach ($word in $line.Words) {
    $r = $word.BoundingRect
    Write-Output ("{0}|{1}|{2}|{3}|{4}" -f $word.Text, [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height)
  }
}
"""
    tmp_ps.write_text(ps, encoding="utf-8")
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp_ps)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
    finally:
        for p in (tmp_img, tmp_ps):
            try:
                p.unlink()
            except Exception:
                pass
    words = []
    for line in (r.stdout or "").splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        parts = line.rsplit("|", 4)
        if len(parts) != 5:
            continue
        text, x, y, w, h = parts
        try:
            words.append({"text": text, "x": int(x), "y": int(y), "w": int(w), "h": int(h)})
        except Exception:
            pass
    return words


def _header_kind(text: str) -> str | None:
    """Тип заголовка колонки по OCR-тексту (учитывает обрезанные заголовки)."""
    t = text.strip().lower().rstrip(".…")
    if t.startswith("accessio"):
        return "accession"
    if t.startswith("descript"):
        return "description"
    return None


def _column_bounds(headers: list[dict], idx: int, image_width: int) -> tuple[int, int]:
    """Границы колонки по соседним заголовкам: слева — после предыдущего
    заголовка, справа — перед следующим. Позиции колонок на экране не фиксированы."""
    h = headers[idx]
    left = h["x"] - 25
    if idx > 0:
        prev_right = headers[idx - 1]["x"] + headers[idx - 1]["w"]
        if prev_right > left:
            left = (prev_right + h["x"]) // 2
    right = image_width
    if idx + 1 < len(headers):
        right = max(left + 1, headers[idx + 1]["x"] - 15)
    return left, right


def extract_study_info_from_words(words: list[dict], row_ys: list[int],
                                  y0: int = 250, image_width: int = 1280) -> list[dict]:
    """Чистая логика: слова OCR (координаты в обрезанной картинке) -> по строке
    {accession, description}. Колонки определяются по заголовкам на экране,
    значения берутся строго под своими заголовками, строки — по ближайшему Y."""
    empty = [{"accession": None, "description": None} for _ in row_ys]
    if not row_ys or not words:
        return empty

    def cy(w):
        return y0 + w["y"] + w["h"] // 2

    def cx(w):
        return w["x"] + w["w"] // 2

    # Заголовки колонок — слова заметно выше первой строки данных,
    # строго на одной горизонтальной строке (чтобы строка фильтра вроде
    # 'thyroid' под 'Description' и текст боковой панели не сдвигали границы).
    first_row_y = min(row_ys)
    candidates = [w for w in words if cy(w) < first_row_y - 12]
    acc_cands = sorted((w for w in candidates if _header_kind(w["text"]) == "accession"), key=cy)
    desc_cands = sorted((w for w in candidates if _header_kind(w["text"]) == "description"), key=cy)
    header_pair = None
    for a in acc_cands:
        for d in desc_cands:
            if abs(cy(a) - cy(d)) <= 12:
                pair_y = (cy(a) + cy(d)) / 2.0
                if header_pair is None or pair_y < header_pair:
                    header_pair = pair_y
    if header_pair is None:
        return empty

    headers = sorted(
        (w for w in candidates if abs(cy(w) - header_pair) <= 12),
        key=lambda w: (w["x"], w["y"]),
    )
    targets: dict[str, tuple[int, int]] = {}
    for idx, hword in enumerate(headers):
        kind = _header_kind(hword["text"])
        if kind and kind not in targets:
            targets[kind] = _column_bounds(headers, idx, image_width)
    if "accession" not in targets or "description" not in targets:
        return empty

    # Допуск по Y: половина шага строк, но не больше 18 px.
    tol = 18
    if len(row_ys) > 1:
        spacing = min(b - a for a, b in zip(row_ys, row_ys[1:]) if b > a) if len(row_ys) > 1 else 32
        tol = max(8, min(18, spacing // 2 - 2))

    # Слово -> строка (ближайшая по Y в пределах допуска).
    word_row: dict[int, int] = {}
    for wi, w in enumerate(words):
        y = cy(w)
        best_i, best_d = None, tol + 1
        for i, ry in enumerate(row_ys):
            d = abs(y - ry)
            if d < best_d:
                best_i, best_d = i, d
        if best_i is not None:
            word_row[wi] = best_i

    acc_left, acc_right = targets["accession"]
    desc_left, desc_right = targets["description"]

    result = []
    for i in range(len(row_ys)):
        row_words = [(wi, words[wi]) for wi, r in word_row.items() if r == i]

        acc = None
        acc_words = [w for _, w in row_words
                     if acc_left <= w["x"] < acc_right
                     and ACC_RE.match(w["text"].strip())
                     and any(ch.isdigit() for ch in w["text"])]
        if acc_words:
            acc_words.sort(key=lambda w: w["x"])
            acc = acc_words[0]["text"].strip()

        desc_words = [w for _, w in row_words
                      if desc_left <= w["x"] < desc_right
                      and any(ch.isalnum() for ch in w["text"])]
        desc_words.sort(key=lambda w: w["x"])
        desc = " ".join(w["text"].strip() for w in desc_words).strip() or None

        result.append({"accession": acc, "description": desc})
    return result


def extract_study_info(grab: win32.Grabber, row_ys: list[int]) -> list[dict]:
    """Прочитать Accession и Description для каждой строки AE через OCR."""
    y0 = 250
    y1 = max(620, min(1024, (max(row_ys) + 40) if row_ys else 620))
    shot = grab.rgb((0, y0, 1280, y1))
    words = _ocr_words(shot)
    return extract_study_info_from_words(words, row_ys, y0=y0, image_width=shot.shape[1])


def extract_accession_codes(grab: win32.Grabber, row_ys: list[int]) -> list[str | None]:
    """Совместимый враппер: только Accession по строкам."""
    return [info["accession"] for info in extract_study_info(grab, row_ys)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Пакетный захват исследований из окна Archive Explorer")
    ap.add_argument("--out-root", default=None,
                    help="корень для папок захвата (по умолчанию data_root/exams)")
    ap.add_argument("--no-raw", action="store_true", help="не сохранять отдельные кадры (по умолчанию сохраняются)")
    ap.add_argument("--config", default=None, help="путь к config.json")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    out_root = Path(args.out_root) if args.out_root else Path(cfg["data_root"]) / "exams"
    out_root.mkdir(parents=True, exist_ok=True)

    def log(msg: str):
        print(msg, flush=True)

    inp = win32.Input(cfg=cfg)
    grab = win32.Grabber()
    ts = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    results = []
    try:
        win32.focus_window(inp.hwnd, settle=0.4)
        rows = detect_study_rows(grab)
        if not rows:
            log("ABORT: в окне не найдено строк исследований (открой Archive Explorer со списком)")
            return 2
        log(f"найдено исследований: {len(rows)} (y={rows})")

        from PIL import Image
        index_dir = Path(cfg["data_root"]) / "_index"
        index_dir.mkdir(parents=True, exist_ok=True)
        ae_shot = grab.rgb((0, 250, 1280, 620))
        Image.fromarray(ae_shot).save(index_dir / f"batch_{ts}_ae.png")

        infos = extract_study_info(grab, rows)
        for i, (ry, info) in enumerate(zip(rows, infos), 1):
            log(f"  строка {i} y={ry} -> код={info['accession'] or '(не распознан)'}, "
                f"description={info['description'] or '(не распознан)'}")
        if any(info["accession"] is None or info["description"] is None for info in infos):
            log("ABORT: не удалось прочитать Accession и/или Description для всех строк.")
            log("Сделай колонки 'Accession' и 'Description' видимыми в списке Archive Explorer (прокрути колонки так, чтобы были видны заголовки и значения), затем запусти снова.")
            return 2

        for k, y in enumerate(rows):
            acc = infos[k]["accession"]
            desc = infos[k]["description"]
            name = acc
            log(f"--- исследование {k + 1}/{len(rows)}: y={y}, папка={desc}/{name}")
            inp.click(500, y, button="right", wait=0.8)
            inp.key(VK_DOWN); time.sleep(0.25)
            inp.key(VK_DOWN); time.sleep(0.25)
            inp.key(VK_RETURN)
            if not wait_viewer(grab):
                log("ABORT: вьювер не открылся")
                break
            time.sleep(1.0)
            inp.click(640, 500, wait=0.3)
            inp.hotkey(VK_CONTROL, VK_R)  # закрыть Report Browser (toggle; панель может быть на 2-м мониторе)
            time.sleep(1.2)
            out_dir = out_root / paths.body_dir_name(desc) / name
            res = capture_series(cfg, code=name, out_dir=out_dir, frame_count=None,
                                 save_raw=(not args.no_raw), log=log, description=desc)
            results.append({"name": f"{desc}/{name}", **{k2: res[k2] for k2 in
                                            ("frames", "elapsed_s", "stalls", "identical_pairs", "stop")}})
            inp.click(640, 500, wait=0.5)
            inp.hotkey(VK_CONTROL, VK_3)  # закрыть исследование
            time.sleep(3.0)
            if not detect_study_rows(grab):
                log("ABORT: окно списка исследований не вернулось")
                break
    finally:
        grab.close()

    log("ИТОГО:")
    for r in results:
        log(f"  {r['name']}: {r['frames']} кадров, {r['elapsed_s']} с, "
            f"сбоев {r['stalls']}, повторов {len(r['identical_pairs'])}, стоп {r['stop']}")
    log(f"папки: {out_root}")
    return 0 if len(results) == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
