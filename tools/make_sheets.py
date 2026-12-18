import glob, os, sys
from PIL import Image, ImageDraw

d = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(d, '_sheets')
os.makedirs(out, exist_ok=True)
fs = sorted(glob.glob(os.path.join(d, 'frame_*.png')))
CW, CH = 480, 379
COLS, ROWS = 4, 3
PER = COLS * ROWS
n = 0
for s in range(0, len(fs), PER):
    chunk = fs[s:s + PER]
    sheet = Image.new('RGB', (COLS * CW, ROWS * CH), (0, 0, 0))
    dr = ImageDraw.Draw(sheet)
    for k, f in enumerate(chunk):
        r, c = divmod(k, COLS)
        im = Image.open(f).convert('RGB').resize((CW, CH), Image.LANCZOS)
        sheet.paste(im, (c * CW, r * CH))
        idx = os.path.basename(f).replace('frame_', '').replace('.png', '')
        dr.rectangle([c * CW, r * CH, c * CW + 78, r * CH + 20], fill=(0, 0, 0))
        dr.text((c * CW + 4, r * CH + 4), f'#{int(idx)}', fill=(255, 255, 0))
    n += 1
    p = os.path.join(out, f'sheet_{n:02d}.png')
    sheet.save(p)
    print(p)
print('total frames', len(fs), 'sheets', n)
