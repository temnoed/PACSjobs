import ctypes, time, hashlib, os, sys, json, tempfile
from ctypes import wintypes
from PIL import Image, ImageGrab, ImageDraw

CODE = sys.argv[1]
MAXF = int(sys.argv[2]) if len(sys.argv) > 2 else 400
OUTDIR = os.path.join(tempfile.gettempdir(), 'opencode', 'fast_' + CODE)
os.makedirs(OUTDIR, exist_ok=True)
for f in os.listdir(OUTDIR):
    try:
        os.remove(os.path.join(OUTDIR, f))
    except Exception:
        pass

IMG = (263, 298, 790, 715)     # ultrasound fan area only (no PHI)
IND = (2, 325, 160, 355)       # "<0.0 - 0 (ALL)>" indicator line

u = ctypes.windll.user32
def find():
    t = {}
    E = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, l):
        if not u.IsWindowVisible(h):
            return True
        c = ctypes.create_unicode_buffer(256); u.GetClassNameW(h, c, 256)
        r = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(r))
        if 'appstreamclient' in c.value and (r.right - r.left) > 800:
            t['hwnd'] = h
        return True
    u.EnumWindows(E(cb), 0)
    return t.get('hwnd')

u.SetForegroundWindow(find())
time.sleep(0.6)

def click(x, y, wait=0.4):
    u.SetCursorPos(x, y); time.sleep(0.1)
    u.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.06)
    u.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(wait)

def down():
    u.keybd_event(0x28, 0, 0, 0); time.sleep(0.04)
    u.keybd_event(0x28, 0, 2, 0)

def g_img():
    return ImageGrab.grab(bbox=IMG)

def g_ind():
    return ImageGrab.grab(bbox=IND).convert('L').tobytes()

def same(a, b, tol=40, maxdiff=2):
    if a == b:
        return True
    if len(a) != len(b):
        return False
    d = 0
    for x, y in zip(a, b):
        if abs(x - y) > tol:
            d += 1
            if d > maxdiff:
                return False
    return True

T0 = time.time()
# close Report Browser popup if it is on screen (light grey dialog over image area)
try:
    px = ImageGrab.grab(bbox=(700, 600, 701, 601)).getpixel((0, 0))
    lum = sum(px[:3]) / 3 if isinstance(px, tuple) else px
except Exception:
    lum = 0
if lum > 140:
    click(1171, 173, wait=1.5)
    print('popup closed', flush=True)

click(500, 500, wait=0.5)
im0 = g_img()
ind0 = g_ind()
frames = [im0]
inds = [ind0]
times = []
print('start frame 1', flush=True)

stop = 'max'
for i in range(MAXF):
    t0 = time.time()
    prev_ind = inds[-1]
    changed = False
    for attempt in range(3):
        down()
        deadline = t0 + 1.6
        while time.time() < deadline:
            ind = g_ind()
            if not same(ind, prev_ind):
                changed = True
                break
            time.sleep(0.035)
        if changed:
            break
        click(500, 500, wait=0.25)
    if not changed:
        stop = 'no change'
        print('stop: indicator did not change at', len(frames) + 1, flush=True)
        break

    # capture image, require two identical grabs (max 3 tries)
    prev_img = None
    img = None
    for k in range(4):
        cur = g_img()
        if prev_img is not None:
            diff = 0
            a, b = cur.tobytes(), prev_img.tobytes()
            for j in range(0, len(a), 11):
                if abs(a[j] - b[j]) > 25:
                    diff += 1
            if diff < 40:
                img = cur
                break
        prev_img = cur
        time.sleep(0.07)
    if img is None:
        img = prev_img

    if same(ind, ind0):
        stop = 'wrap'
        print('wrap at', len(frames) + 1, flush=True)
        break

    frames.append(img)
    inds.append(ind)
    times.append(time.time() - t0)
    if len(frames) % 20 == 0:
        avg = sum(times) / len(times)
        print(f'{len(frames)} frames, avg {avg:.2f}s/frame, total {time.time()-T0:.0f}s', flush=True)

n = len(frames)
elapsed = time.time() - T0
avg = elapsed / max(n, 1)
print(f'TOTAL {n} frames in {elapsed:.1f}s = {avg:.2f}s/frame, stop={stop}', flush=True)

# contact sheets 4x3
CW, CH = IMG[2] - IMG[0], IMG[3] - IMG[1]
TW, TH = 480, int(480 * CH / CW)
COLS, ROWS = 4, 3
PER = COLS * ROWS
sheets = 0
for s in range(0, n, PER):
    chunk = frames[s:s + PER]
    sh = Image.new('RGB', (COLS * TW, ROWS * TH), (0, 0, 0))
    dr = ImageDraw.Draw(sh)
    for k, im in enumerate(chunk):
        r, c = divmod(k, COLS)
        sh.paste(im.convert('RGB').resize((TW, TH), Image.LANCZOS), (c * TW, r * TH))
        dr.rectangle([c * TW, r * TH, c * TW + 70, r * TH + 18], fill=(0, 0, 0))
        dr.text((c * TW + 4, r * TH + 3), f'#{s + k + 1}', fill=(255, 255, 0))
    sheets += 1
    sh.save(os.path.join(OUTDIR, f'sheet_{sheets:02d}.png'))

with open(os.path.join(OUTDIR, 'meta.json'), 'w', encoding='utf-8') as f:
    json.dump({'code': CODE, 'frames': n, 'elapsed_s': round(elapsed, 1),
               's_per_frame': round(avg, 2), 'stop': stop, 'sheets': sheets}, f)
print('sheets', sheets, 'dir', OUTDIR, flush=True)
