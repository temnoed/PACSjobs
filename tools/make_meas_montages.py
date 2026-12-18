import os, sys, json
from PIL import Image, ImageDraw
PACS_ROOT = os.environ.get('PACS_ROOT', r'E:\PACS-Exams\exams')

for code in sys.argv[1:]:
    base = os.path.join(PACS_ROOT, code, 'frames')
    det = json.load(open(os.path.join(PACS_ROOT, code, '_meas_detect.json'), encoding='utf-8'))
    cand = det['candidates']
    strips = []
    for n in cand:
        im = Image.open(os.path.join(base, f'frame_{n:03d}.png')).convert('RGB')
        w, h = im.size
        box = im.crop((0, h-90, 220, h))
        box = box.resize((box.width*3, box.height*3), Image.LANCZOS)
        canvas = Image.new('RGB', (box.width+110, box.height), (255, 255, 255))
        canvas.paste(box, (110, 0))
        d = ImageDraw.Draw(canvas)
        d.text((5, box.height//3), f'f{n:03d}', fill=(255, 0, 0))
        strips.append(canvas)
    W = max(s.width for s in strips); H = sum(s.height for s in strips)
    out = Image.new('RGB', (W, H), (255, 255, 255))
    y = 0
    for s in strips:
        out.paste(s, (0, y)); y += s.height
    p = os.path.join(PACS_ROOT, code, 'meas_montage.png')
    out.save(p)
    print(p, 'candidates', cand)
