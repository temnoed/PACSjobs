import ctypes, time, sys, os, json
from ctypes import wintypes
from PIL import ImageGrab
PACS_ROOT = os.environ.get('PACS_ROOT', r'E:\PACS-Exams\exams')

CODE = sys.argv[1]
MAXF = int(sys.argv[2]) if len(sys.argv) > 2 else 200
OUT = os.path.join(PACS_ROOT, CODE, 'meas_recap')
os.makedirs(OUT, exist_ok=True)

IND = (2, 325, 160, 355)
WIN_L = (80, 810, 205, 885)
WIN_R = (760, 810, 920, 885)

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

def click(x, y, wait=0.5):
    u.SetCursorPos(x, y); time.sleep(0.12)
    u.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.06)
    u.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(wait)

def down():
    u.keybd_event(0x28, 0, 0, 0); time.sleep(0.04)
    u.keybd_event(0x28, 0, 2, 0)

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

def win_mean(box):
    im = ImageGrab.grab(bbox=box).convert('L')
    px = list(im.getdata())
    return sum(px) / len(px)

def step_down(prev_ind):
    for attempt in range(3):
        down()
        deadline = time.time() + 1.4
        while time.time() < deadline:
            ind = g_ind()
            if not same(ind, prev_ind):
                return ind
            time.sleep(0.035)
        click(500, 500, wait=0.3)
    return g_ind()

try:
    px = ImageGrab.grab(bbox=(700, 600, 701, 601)).getpixel((0, 0))
    lum = sum(px[:3]) / 3 if isinstance(px, tuple) else px
except Exception:
    lum = 0
if lum > 140:
    click(1171, 173, wait=1.2)
    print('popup closed', flush=True)

click(500, 500, wait=0.6)
ind0 = g_ind()
ind = ind0
found = []
pos = 1
for i in range(MAXF):
    time.sleep(0.25)
    ml = win_mean(WIN_L)
    mr = win_mean(WIN_R)
    if ml > 6 or mr > 6:
        side = 'L' if ml >= mr else 'R'
        print(f'pos {pos}: window {side} meanL={ml:.1f} meanR={mr:.1f}', flush=True)
        im = ImageGrab.grab(bbox=(0, 0, 1300, 1000))
        im.save(os.path.join(OUT, f'scan_{pos:03d}.png'))
        found.append({'pos': pos, 'side': side, 'meanL': round(ml, 1), 'meanR': round(mr, 1)})
    ind = step_down(ind)
    if same(ind, ind0):
        print('wrap at', pos + 1, flush=True)
        break
    pos += 1

print('found', found, flush=True)
with open(os.path.join(OUT, 'scan_found.json'), 'w', encoding='utf-8') as f:
    json.dump(found, f)
print('done, total positions', pos)
