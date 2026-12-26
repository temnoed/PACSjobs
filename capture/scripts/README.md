# scripts — точки входа захвата

Все команды запускаются из корня `E:\PACS`; конфиг берётся из
`capture\config\config.json` (или `capture\config\config.example.json`).

| Команда | Назначение |
|---|---|
| `python capture\scripts\capture_batch.py [--out-root ПАПКА] [--no-raw]` | Пакетный захват всех исследований, видимых в Archive Explorer: OCR колонок Accession/Description, папки `exams\<Description>\<КОД>\`, захват clipboard + обезличивание в памяти, `raw\` по умолчанию и `meta.json`. |
| `python capture\scripts\capture_study.py <КОД> [--count N] [--max N] [--no-raw] [--out ПАПКА]` | Захват одного уже открытого во вьювере исследования. |
| `python capture\scripts\anonymize_exams.py [--dry-run] [--all] [--out-root DIR] [<папка> ...]` | Пост-обезличивание уже сохранённых исследований тем же детектором; уже обезличенные (по `meta.json` и нулевой верхней полосе) пропускает. |

## Общие требования

- PACS — только чтение: никаких измерений, аннотаций, отчётов и изменения
  настроек Windows.
- Все клинические данные и кадры пишутся только в `data_root` (`E:\PACS-Exams`);
  в репозиторий не попадают коды исследований, PHI и изображения.
- Команда не пишет ничего вне `data_root`, кроме своего кода и логов.
- При ошибке — понятное сообщение и код возврата, без traceback с путями
  к данным в публичных логах.
