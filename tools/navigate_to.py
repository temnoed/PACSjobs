import ctypes, time, sys
from ctypes import wintypes
from PIL import ImageGrab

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

# close Report Browser popup if present
try:
    px = ImageGrab.grab(bbox=(700, 600, 701, 601)).getpixel((0, 0))
    lum = sum(px[:3]) / 3 if isinstance(px, tuple) else px
except Exception:
    lum = 0
if lum > 140:
    click(1171, 173, wait=1.2)
    print('popup closed', flush=True)

click(500, 500, wait=0.6)
target = int(sys.argv[1])  # 1-based frame number from start
for i in range(target - 1):
    down()
    time.sleep(0.45)
time.sleep(1.0)
# settle: two identical grabs check not needed, just screenshot full
im = ImageGrab.grab(bbox=(0, 0, 1300, 1000))
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(tempfile.gettempdir(), 'opencode', 'nav_now.png')
im.save(out)
print('saved', out, 'target', target, flush=True)
