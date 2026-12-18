import ctypes, time, sys
from ctypes import wintypes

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
    u.SetCursorPos(x, y); time.sleep(0.1)
    u.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.06)
    u.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(wait)

def dbl(x, y, wait=2.0):
    u.SetCursorPos(x, y); time.sleep(0.1)
    for _ in range(2):
        u.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.06)
        u.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(0.08)
    time.sleep(wait)

y = int(sys.argv[1])
click(120, 737, wait=1.2)       # back to list
dbl(600, y, wait=2.2)           # open patient folder
click(400, 352, wait=0.9)       # select study
click(120, 172, wait=2.0)       # Load
print('load clicked, waiting', flush=True)
time.sleep(16)
print('done', flush=True)
