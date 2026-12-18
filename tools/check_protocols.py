import os, re, sys
PACS_ROOT = os.environ.get('PACS_ROOT', r'E:\PACS-Exams\exams')

codes = sys.argv[1:]
for code in codes:
    p = os.path.join(PACS_ROOT, code, code + '.txt')
    if not os.path.exists(p):
        print(code, 'NO PROTOCOL')
        continue
    t = open(p, encoding='utf-8').read()
    issues = []
    if '*' in t:
        issues.append(f"contains * : {t.count('*')}")
    if '\u05d2\u05e1' in t:  # גס
        issues.append('contains גס')
    # bullet / numbered list lines
    for i, line in enumerate(t.splitlines(), 1):
        s = line.strip()
        if re.match(r'^[-*•]\s', s) or re.match(r'^\d+[.)]\s', s):
            issues.append(f'list line {i}: {s[:60]}')
    # dimension separators x / * between digits
    if re.search(r'\d\s*[xX\*]\s*\d', t):
        issues.append('digit-x-digit found')
    # spaces around #
    if re.search(r'\d\s+#|#\s+\d', t):
        issues.append('spaces around #')
    # latin x letters anywhere (excluding TR etc none expected)
    xs = [m.start() for m in re.finditer(r'[xX]', t)]
    if xs:
        issues.append(f'latin x count {len(xs)} contexts: {[t[max(0,j-15):j+15] for j in xs[:3]]}')
    # dimensions present
    dims = re.findall(r'\d+(?:#\d+)+', t)
    print(code, 'OK' if not issues else 'ISSUES', '| dims:', dims, '| lines:', len(t.splitlines()))
    for i in issues:
        print('   -', i)
