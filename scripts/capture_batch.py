"""Пакетный захват всех исследований, которые сейчас в окне Archive Explorer.

Использование:
    python scripts/capture_batch.py [--out-root ПАПКА] [--raw]

Для каждой строки списка исследований по порядку:
    Load -> Ctrl+R (закрыть Report Browser) -> Alt+F11 (Images Only)
    -> шаг Down до последнего кадра (упор) -> Alt+F11 обратно -> Ctrl+3.

Папки автоматически именуются по коду Accession из столбца Accession в AE
(читается через Windows OCR). Если код не удалось распознать — row_01, row_02...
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

from engine.common import win32  # noqa: E402
from engine.common.config import load_config  # noqa: E402
from engine.capture.images_only import capture_down_images_only  # noqa: E402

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
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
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


def extract_accession_codes(grab: win32.Grabber, row_ys: list[int]) -> list[str | None]:
    """Прочитать коды Accession из AE через OCR и сопоставить строкам по Y.

    Ищет заголовок колонки 'Accession' и берёт значения строго под ним.
    Если колонка Accession не видна на экране — возвращает None для всех строк.
    """
    y0, y1 = 250, 620
    shot = grab.rgb((0, y0, 1280, y1))
    words = _ocr_words(shot)

    # Найти заголовок колонки Accession
    header = None
    for w in words:
        if w["text"].strip().lower() == "accession":
            header = w
            break
    if header is None:
        # Колонка Accession не видна (возможно, горизонтально проскроллена)
        return [None for _ in row_ys]

    hx1 = header["x"] - 20
    hx2 = header["x"] + header["w"] + 120  # колонка шире заголовка

    candidates = []
    for w in words:
        text = w["text"].strip()
        if w is header:
            continue
        # только в пределах колонки Accession
        if w["x"] < hx1 or w["x"] > hx2:
            continue
        if not ACC_RE.match(text):
            continue
        if not any(ch.isdigit() for ch in text):
            continue
        screen_y = y0 + w["y"] + w["h"] // 2
        candidates.append({"text": text, "screen_y": screen_y})
    candidates.sort(key=lambda c: c["screen_y"])

    result: list[str | None] = []
    used: set[int] = set()
    for ry in row_ys:
        best = None
        best_dist = 30
        for i, c in enumerate(candidates):
            if i in used:
                continue
            dist = abs(c["screen_y"] - ry)
            if dist < best_dist:
                best_dist = dist
                best = i
        if best is not None:
            used.add(best)
            result.append(candidates[best]["text"])
        else:
            result.append(None)
    return result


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

        accessions = extract_accession_codes(grab, rows)
        for i, (ry, acc) in enumerate(zip(rows, accessions), 1):
            log(f"  строка {i} y={ry} -> accession={acc or '(не распознан)'}")
        if any(a is None for a in accessions):
            log("ABORT: не удалось прочитать Accession для всех строк.")
            log("Сделай колонку 'Accession' видимой в списке Archive Explorer (прокрути колонки так, чтобы было видно заголовок Accession и значения), затем запусти снова.")
            return 2

        for k, y in enumerate(rows):
            acc = accessions[k] if k < len(accessions) else None
            name = acc if acc else f"row_{k + 1:02d}"
            log(f"--- исследование {k + 1}/{len(rows)}: y={y}, папка={name}")
            inp.click(500, y, button="right", wait=0.8)
            inp.key(VK_DOWN); time.sleep(0.25)
            inp.key(VK_DOWN); time.sleep(0.25)
            inp.key(VK_RETURN)
            if not wait_viewer(grab):
                log("ABORT: вьювер не открылся")
                break
            time.sleep(1.0)
            inp.click(640, 500, wait=0.3)
            inp.hotkey(VK_CONTROL, VK_R)  # закрыть Report Browser
            time.sleep(1.2)
            out_dir = out_root / name
            res = capture_down_images_only(cfg, name, out_dir, None, (not args.no_raw), log)
            results.append({"name": name, **{k2: res[k2] for k2 in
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
