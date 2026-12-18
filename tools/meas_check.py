import os, sys, tempfile
from PIL import Image, ImageDraw
PACS_ROOT = os.environ.get('PACS_ROOT', r'E:\PACS-Exams\exams')

code = sys.argv[1]
idxs = [int(v) for v in sys.argv[2:]]
base = os.path.join(PACS_ROOT, code, 'frames')
outdir = os.path.join(tempfile.gettempdir(), 'opencode', 'meascheck')
os.makedirs(outdir, exist_ok=True)
strips = []
for n in idxs:
    im = Image.open(os.path.join(base, f'frame_{n:03d}.png')).convert('RGB')
    w,h = im.size
    box = im.crop((0, h-90, 220, h))
    box = box.resize((box.width*3, box.height*3), Image.LANCZOS)
    canvas = Image.new('RGB', (box.width+110, box.height), (255,255,255))
    canvas.paste(box,(110,0))
    d = ImageDraw.Draw(canvas)
    d.text((5, box.height//3), f'f{n:03d}', fill=(255,0,0))
    strips.append(canvas)
W = max(s.width for s in strips); H = sum(s.height for s in strips)
out = Image.new('RGB',(W,H),(255,255,255))
y=0
for s in strips:
    out.paste(s,(0,y)); y+=s.height
out.save(os.path.join(outdir, f'{code}_meas.png'))
print(os.path.join(outdir, f'{code}_meas.png'), out.size)
