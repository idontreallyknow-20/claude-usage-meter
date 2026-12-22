"""Claude meter: a small always-on widget with the Claude plan's weekly and 5-hour usage.

Sits in the top strip of the main screen that GlazeWM keeps free (outer gap 56 px), right end. Always on top, never
takes focus, clicks pass through it, no taskbar button. Hides while a fullscreen app covers the main screen. One copy
only. Reads ~/.claude/statusline/limits-*.json (see meter_core.py); nothing leaves this PC.
"""
import ctypes
import os
import sys
import time
import tkinter as tk
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import meter_core as core  # noqa: E402
import meter_render as mr  # noqa: E402
from PIL import ImageTk  # noqa: E402

u32 = ctypes.windll.user32
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateMutexW.restype = wintypes.HANDLE
k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
u32.GetParent.restype = wintypes.HWND
u32.GetForegroundWindow.restype = wintypes.HWND
u32.MonitorFromPoint.restype = wintypes.HMONITOR
u32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             ctypes.c_uint]
u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
_mutex = None  # held for the life of the process: the one-copy guard
LOG = os.path.join(os.environ.get("APPDATA", HERE), "ClaudeMeter", "meter.log")
STRIP = 56       # GlazeWM's outer_gap top, px at 96 dpi
RIGHT_GAP = 16   # GlazeWM's outer_gap right
READ_EVERY = 5000   # ms
CHECK_EVERY = 1000  # ms: fullscreen check and staying on top
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_LAYERED = 0x20, 0x80, 0x08000000, 0x80000
HWND_TOPMOST = wintypes.HWND(-1)
SWP_FLAGS = 0x0001 | 0x0002 | 0x0010  # NOSIZE | NOMOVE | NOACTIVATE
SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
SKIP_TITLES = {"Command Centre focus"}  # the timer backdrop spans the screens on purpose


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > 256_000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


def main_monitor():
    hm = u32.MonitorFromPoint(wintypes.POINT(0, 0), 1)  # the primary screen holds 0,0
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    u32.GetMonitorInfoW(hm, ctypes.byref(mi))
    return hm, mi.rcMonitor


def dpi_scale(hm):
    x, y = wintypes.UINT(), wintypes.UINT()
    try:
        ctypes.windll.shcore.GetDpiForMonitor(hm, 0, ctypes.byref(x), ctypes.byref(y))
        return x.value / 96 if x.value else 1.0  # a failed call reports through its HRESULT and leaves 0
    except (OSError, AttributeError):
        return 1.0


def fullscreen_on(rect):
    """True when the front window covers the whole main screen (a game, F11, a fullscreen video)."""
    hw = u32.GetForegroundWindow()
    if not hw:
        return False
    cls, title = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hw, cls, 64)
    u32.GetWindowTextW(hw, title, 256)
    if cls.value in SKIP_CLASSES or title.value in SKIP_TITLES:
        return False
    if u32.GetWindowLongW(hw, -16) & 0x00C00000 == 0x00C00000:  # WS_CAPTION: a maximised app window, not fullscreen
        return False
    r = wintypes.RECT()
    if not u32.GetWindowRect(hw, ctypes.byref(r)):
        return False
    return r.left <= rect.left and r.top <= rect.top and r.right >= rect.right and r.bottom >= rect.bottom


class Meter:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.title("Claude meter")
        self.root.configure(bg="#0b1122")
        self.label = tk.Label(self.root, bd=0, highlightthickness=0, bg="#0b1122")
        self.label.pack()
        self.hm, self.rect = main_monitor()
        self.scale = dpi_scale(self.hm)
        self.key, self.photo, self.hidden, self.hwnd, self.broken = None, None, False, None, False
        self.read()
        self.place()
        self.root.deiconify()
        self.root.update_idletasks()
        self.style()
        self.root.after(CHECK_EVERY, self.check)

    def style(self):
        self.hwnd = u32.GetParent(wintypes.HWND(self.root.winfo_id())) or wintypes.HWND(self.root.winfo_id())
        ex = u32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        u32.SetWindowLongW(self.hwnd, GWL_EXSTYLE,
                           ex | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED)
        self.root.attributes("-alpha", 0.97)  # layered: the click-through style needs it
        self.root.attributes("-topmost", True)

    def place(self):
        w, h = round(mr.BASE_W * self.scale), round(mr.BASE_H * self.scale)
        x = self.rect.right - w - round(RIGHT_GAP * self.scale)
        y = self.rect.top + max(0, (round(STRIP * self.scale) - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def read(self):
        try:
            self.draw()
        finally:  # the loop must outlive any failure, or the last image would stay up for good
            self.root.after(READ_EVERY, self.read)

    def draw(self):
        try:
            v, err = core.safe_view(core.load, time.time())
            if err:
                log(f"read: {type(err).__name__}: {err}")
            key = (v.kind, tuple((r.label, r.pct, r.note, r.state) for r in v.rows), self.scale)
            if key != self.key:
                self.photo = ImageTk.PhotoImage(mr.render(v, self.scale))
                self.label.configure(image=self.photo)
                self.key = key
            self.broken = False
        except Exception as e:  # never die, and never leave old numbers up after a failure: drop to "waiting"
            log(f"read: {type(e).__name__}: {e}")
            self.key = None
            try:
                self.photo = ImageTk.PhotoImage(mr.render(core.View("none"), self.scale))
                self.label.configure(image=self.photo)
            except Exception as e2:  # can't even draw "waiting": show nothing rather than something stale
                log(f"read fallback: {type(e2).__name__}: {e2}")
                self.broken = True
                self.hidden = True
                self.root.attributes("-alpha", 0.0)

    def check(self):
        try:
            hm, rect = main_monitor()
            if (rect.left, rect.top, rect.right, rect.bottom) != (self.rect.left, self.rect.top, self.rect.right,
                                                                   self.rect.bottom) or dpi_scale(hm) != self.scale:
                self.hm, self.rect, self.scale = hm, rect, dpi_scale(hm)
                self.key = None
                self.place()
                self.draw()  # redraw at the new scale now, not at the next read
            hide = self.broken or fullscreen_on(self.rect)
            if hide != self.hidden:
                self.root.attributes("-alpha", 0.0 if hide else 0.97)
                self.hidden = hide
            if not hide and self.hwnd:  # other topmost windows come and go: stay above them, without focus
                u32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_FLAGS)
        except Exception as e:
            log(f"check: {type(e).__name__}: {e}")
        self.root.after(CHECK_EVERY, self.check)


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass
    global _mutex
    _mutex = k32.CreateMutexW(None, False, "Local\\ClaudeMeterOneCopy")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return
    if not _mutex:
        log("one-copy guard unavailable (CreateMutexW failed); running anyway")
    log("started")
    Meter().root.mainloop()


if __name__ == "__main__":
    main()
