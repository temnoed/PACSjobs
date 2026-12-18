"""Проверка репозитория на данные пациентов перед коммитом.

Ищет коды исследований (MRW...), израильские ID (9 цифр), шапки с ФИО,
файлы изображений и похожие на протоколы файлы с кодами.

Запуск из корня репозитория:
    python tools/check_no_phi.py

Код возврата 1, если что-то найдено.
"""
import os
import re
import sys

SKIP_DIRS = {'.git', '__pycache__', '.venv', 'venv', 'node_modules'}
TEXT_EXT = {'.md', '.txt', '.py', '.ps1', '.json', '.yml', '.yaml', '.csv', '.html', '.js'}
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.bmp', '.dcm', '.dicom', '.tif', '.tiff'}

PATTERNS = [
    (re.compile(r'MRW\d{6,}'), 'код исследования (Accession)'),
    (re.compile(r'(?<![\d.])\d{9}(?![\d.])'), '9-значный номер (ID)'),
    (re.compile(r'ת\.ז'), 'номер удостоверения личности'),
    (re.compile(r'הנדון\s*:'), 'шапка с именем пациента'),
    (re.compile(r'Accession\s*(Number|#)?\s*[:=]', re.I), 'поле Accession'),
]

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
issues = []
scanned = 0

for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
    for name in filenames:
        path = os.path.join(dirpath, name)
        rel = os.path.relpath(path, root)
        ext = os.path.splitext(name)[1].lower()

        if ext in IMAGE_EXT:
            issues.append(f'{rel}: файл изображения (данные пациента?)')
            continue
        if re.match(r'MRW', name, re.I):
            issues.append(f'{rel}: имя файла содержит код исследования')
            continue
        if ext not in TEXT_EXT:
            continue

        scanned += 1
        try:
            text = open(path, encoding='utf-8', errors='replace').read()
        except OSError as exc:
            issues.append(f'{rel}: не читается ({exc})')
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for rx, label in PATTERNS:
                if rx.search(line):
                    issues.append(f'{rel}:{lineno}: {label}: {line.strip()[:90]}')

print(f'проверено текстовых файлов: {scanned}')
if issues:
    print(f'НАЙДЕНО {len(issues)} проблем:')
    for item in issues:
        print('  -', item)
    sys.exit(1)

print('OK: кодов исследований, ID и изображений не найдено')
