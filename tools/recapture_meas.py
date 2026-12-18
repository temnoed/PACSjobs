import ctypes, time, sys, os
from ctypes import wintypes
from PIL import Image, ImageGrab, ImageDraw
PACS_ROOT = os.environ.get('PACS_ROOT', r'E:\PACS-Exams\exams')

CODE = sys.argv[1]
FRAMES = [int(v) for v in sys.argv[2:]]
OUT = os.path.join(PACS_ROOT, CODE, 'meas_recap')
os.makedirs(OUT, exist_ok=True)

FAN = tuple(int(v) for v in os.environ.get('FAN_CROP', '263,298,790,715').split(','))
WIN = tuple(int(v) for v in os.environ.get('WIN_CROP', '760,840,920,892').split(','))
IND = (2, 325, 160, 355)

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

# popup
try:
    px = ImageGrab.grab(bbox=(700, 600, 701, 601)).getpixel((0, 0))
    lum = sum(px[:3]) / 3 if isinstance(px, tuple) else px
except Exception:
    lum = 0
if lum > 140:
    click(1171, 173, wait=1.2)
    print('popup closed', flush=True)

click(500, 500, wait=0.6)
ind = g_ind()
cur = 1
win_strips = []
for target in sorted(FRAMES):
    while cur < target:
        ind = step_down(ind)
        cur += 1
    time.sleep(0.5)
    # settle image: two grabs
    fan = ImageGrab.grab(bbox=FAN)
    time.sleep(0.15)
    fan = ImageGrab.grab(bbox=FAN)
    win = ImageGrab.grab(bbox=WIN)
    ind_im = ImageGrab.grab(bbox=IND)
    # composite: fan + enlarged window below
    win_big = win.resize((win.width * 3, win.height * 3), Image.LANCZOS)
    comp = Image.new('RGB', (fan.width, fan.height + win_big.height + 8), (0, 0, 0))
    comp.paste(fan.convert('RGB'), (0, 0))
    comp.paste(win_big.convert('RGB'), (0, fan.height + 8))
    d = ImageDraw.Draw(comp)
    d.rectangle([0, fan.height + 8, 90, fan.height + 28], fill=(0, 0, 0))
    d.text((4, fan.height + 12), f'#{target}', fill=(255, 255, 0))
    comp.save(os.path.join(OUT, f'frame_{target:03d}.png'))
    # strip for montage: indicator + window
    strip = Image.new('RGB', (win_big.width + 340, win_big.height), (255, 255, 255))
    strip.paste(ind_im.convert('RGB').resize((320, win_big.height), Image.LANCZOS), (0, 0))
    strip.paste(win_big.convert('RGB'), (340, 0))
    win_strips.append((target, strip))
    print(f'captured #{target}', flush=True)

if win_strips:
    W = max(s.width for _, s in win_strips)
    H = sum(s.height + 6 for _, s in win_strips)
    mont = Image.new('RGB', (W, H), (255, 255, 255))
    y = 0
    for target, s in win_strips:
        mont.paste(s, (0, y))
        y += s.height + 6
    mont.save(os.path.join(OUT, 'meas_montage.png'))
    print('montage saved', os.path.join(OUT, 'meas_montage.png'))
print('done')
