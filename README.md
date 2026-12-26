# PACS Engine

Движок для захвата исследований из PACS-вьюера и оформления протоколов УЗИ.
Здесь нет и не должно быть данных пациентов (публичный репозиторий).

## Разделение

| Путь | Что лежит | Можно в git |
|---|---|---|
| `E:\PACS` | код захвата, анализ/шаблоны, общие инструкции, документация | да |
| `E:\PACS-Exams` | папки исследований, кадры, заметки, готовые протоколы | нет |
| GitHub `temnoed/PACSjobs` | публичная копия этого каталога | да |

## Структура

```text
E:\PACS\
├── README.md
├── .gitignore
├── common-instructions.md      общие правила для AI-ассистента (языки, приватность, стиль)
├── start_batch_capture.bat     запуск пакетного захвата (capture\scripts\capture_batch.py)
├── capture\                    захват и обезличивание серий из PACS
│   ├── config\                 config.example.json, локальный config.json (не в git), coordinates.md
│   ├── engine\                 common\, capture\, imaging\, protocol\
│   ├── scripts\                capture_batch.py, capture_study.py, anonymize_exams.py
│   └── tests\                  синтетические тесты (test_anonymize.py, test_ae_ocr.py)
├── analysis\                   разбор снимков, шаблоны, примеры и код анализа
│   ├── README.md
│   ├── src\                    переиспользуемые Python-инструменты анализа (без PHI)
│   └── thyroid\                шаблон, глоссарий, примеры, чек-лист, lessons.md
├── docs\                       архитектура, приватность, конвейер, roadmap
└── tools\                      легаси-скрипты и проверка check_no_phi.py
```

Данные:

```text
E:\PACS-Exams\
├── exams\<Description>\<КОД>\  одно исследование = одна папка (группы по области тела)
├── _index\                     индекс исследований
├── _logs\                      журналы запусков
├── _tmp\                       временные захваты
└── _trash\                     удалённые исследования до очистки
```

Подробнее — `docs/structure.md` и `common-instructions.md`.

## Быстрый старт (захват)

1. Скопировать `capture\config\config.example.json` в `capture\config\config.json`.
2. Проверить `data_root` — сейчас это `E:\PACS-Exams`.
3. Запуск пакетного захвата: `start_batch_capture.bat` или `python capture\scripts\capture_batch.py`.
4. Запуск синтетических тестов: `python -m unittest discover -s capture/tests -p "test_*.py"`.

## Правила

- PACS — только чтение: никаких измерений, аннотаций и отчётов из скриптов.
- Настройки Windows и удалённой сессии не менять.
- В репозитории нет данных пациентов, снимков и кодов исследований; всё пишется только в `data_root`.
- Перед публикацией — проверка `python tools\check_no_phi.py`.

## Текущий статус

Идёт переразделение на `capture\` и `analysis\` (на локальной ветке `beta/capture-analysis`, без отправки в GitHub до завершения тестирования захвата).
Захват серии по умолчанию: `capture/engine/capture/clipboard.py` — Images Only + `Down`, буфер обмена PACS, обезличивание в памяти до записи.
Доменные материалы пока подключены для области `analysis/thyroid/`.
