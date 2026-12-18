import ctypes, time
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

t0 = time.time()
click(102, 175, wait=3.0)
time.sleep(4)
print('close clicked, elapsed', round(time.time() - t0, 1), flush=True)
