# Структура проекта

## Движок: `E:\PACS`

```text
E:\PACS\
├── README.md
├── .gitignore
├── common-instructions.md      общие инструкции для AI-ассистента
├── start_batch_capture.bat     запуск пакетного захвата
├── capture\                    захват и обезличивание
│   ├── config\                 config.example.json, config.json (не в git), coordinates.md
│   ├── engine\
│   │   ├── common\             config.py, paths.py, win32.py
│   │   ├── capture\            clipboard.py, images_only.py, indicator.py, series.py
│   │   ├── imaging\            anonymize.py, sheets.py
│   │   └── protocol\           заготовка пакета (пока пустая)
│   ├── scripts\                capture_study.py, capture_batch.py, anonymize_exams.py
│   └── tests\                  test_anonymize.py, test_ae_ocr.py (синтетические)
├── analysis\                   анализ и оформление протоколов
│   ├── README.md
│   ├── src\                    утилиты анализа (калибровка, кропы, линтинг и др.)
│   └── thyroid\                методика, шаблон, примеры, глоссарий, чек-лист, lessons.md
├── docs\                       workflow.md, privacy.md, recon.md, roadmap.md, structure.md
└── tools\                      легаси-скрипты и check_no_phi.py
```

## Данные: `E:\PACS-Exams`

```
E:\PACS-Exams\
├── README.md
├── exams\
│   └── <Description>\<КОД>\
│       ├── meta.json           статус, число кадров, дата, поля обезличивания
│       ├── raw\                обезличенные кадры в исходном разрешении (по умолчанию)
│       ├── sheets\             контактные листы (опционально)
│       ├── measurements\       композиты «конус + окно»
│       ├── review\             заметки, карта серии, вопросы
│       └── output\             <КОД>.txt и финальные файлы
├── _index\                     индекс исследований
├── _logs\                      журналы запусков
├── _tmp\                       временные захваты
└── _trash\                     удалённые исследования до очистки
```

## Правило именования папок исследований

- `<КОД>` = Accession Number исследования, как он показан в таблице Archive Explorer
  (колонка Accession); `<Description>` = значение колонки Description (область тела,
  как есть из PACS, без нормализации). Папка: `exams\<Description>\<AccessionNumber>\`.
- Количество кадров исследования берём из той же таблицы (колонка # Im...) или из
  меню `All In One #N` во вьювере.
- В коде примера не приводить реальный Accession и не писать его в репозиторий:
  в git не должно быть ни кодов исследований, ни PHI.

## Почему так

- `exams\<Description>\<КОД>\` — одна папка на исследование; по области тела
  исследования сгруппированы в подпапки, внутри — по неизменному коду.
- `raw\` отделён от `sheets\`: полные кадры можно удалить, листы оставить.
- `review\` отделён от `output\`: рабочие заметки не смешиваются с финалом.
- `_tmp\` и `_trash\` — чтобы не засорять папки исследований и иметь
  предсказуемую очистку.
- `_index\` — быстрый поиск и статусы без обхода всех папок.

## Что куда не попадает

| Данные | Движок `E:\PACS` | Репозиторий `temnoed/PACSjobs` | Данные `E:\PACS-Exams` |
|---|---|---|---|
| Код, конфиги, шаблоны | да | да | нет |
| Снимки, листы, замеры | нет | нет | да |
| Заметки по пациенту | нет | нет | да |
| Готовый протокол | нет | нет | да |
| Коды исследований | нет | нет | да |
