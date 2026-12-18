import glob, os, sys, json
from PIL import Image
PACS_ROOT = os.environ.get('PACS_ROOT', r'E:\PACS-Exams\exams')

def detect(frames_dir):
    fs = sorted(glob.glob(os.path.join(frames_dir, 'frame_*.png')))
    out = []
    for f in fs:
        im = Image.open(f).convert('L')
        w, h = im.size
        # measurement window bottom-left: approx x 15..150, y h-63..h in 720x568 crop
        box = im.crop((15, h-63, 150, h))
        px = list(box.getdata())
        mean = sum(px)/len(px)
        bright = sum(1 for v in px if v > 120)
        frac = bright/len(px)
        idx = int(os.path.basename(f).replace('frame_','').replace('.png',''))
        out.append((idx, round(mean,2), round(frac,4)))
    return out

for code in sys.argv[1:]:
    d = os.path.join(PACS_ROOT, code, 'frames')
    if not os.path.isdir(d):
        print(code, 'no frames dir')
        continue
    scores = detect(d)
    cand = [i for i,m,fr in scores if fr > 0.02 or m > 18]
    print(code, 'candidates(frac>0.02 or mean>18):', cand)
    # also print top 15 by mean
    top = sorted(scores, key=lambda t: t[1], reverse=True)[:15]
    print('  top15 by mean:', top)
    with open(os.path.join(PACS_ROOT, code, '_meas_detect.json'),'w',encoding='utf-8') as fh:
        json.dump({'scores':scores,'candidates':cand},fh)
