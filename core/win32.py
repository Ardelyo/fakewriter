"""The Windows side: keyboard hook, key injection, foreground window, window flags."""
import ctypes
import os
import threading
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t
TAG = 0x46575254  # marks our own keystrokes so that the hook lets them through


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):  # only here to give the union its real size
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD),
                ("dwFlags", w.DWORD), ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _U)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", w.DWORD), ("scanCode", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, w.WPARAM, w.LPARAM)


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, args


_sig(user32.SendInput, w.UINT, w.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_sig(user32.SetWindowsHookExW, w.HHOOK, ctypes.c_int, HOOKPROC, w.HINSTANCE, w.DWORD)
_sig(user32.CallNextHookEx, LRESULT, w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM)
_sig(user32.UnhookWindowsHookEx, w.BOOL, w.HHOOK)
_sig(user32.GetMessageW, ctypes.c_int, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
_sig(user32.PostThreadMessageW, w.BOOL, w.DWORD, w.UINT, w.WPARAM, w.LPARAM)
_sig(user32.GetAsyncKeyState, ctypes.c_short, ctypes.c_int)
_sig(user32.GetForegroundWindow, w.HWND)
_sig(user32.GetAncestor, w.HWND, w.HWND, w.UINT)
_sig(user32.GetWindowThreadProcessId, w.DWORD, w.HWND, ctypes.POINTER(w.DWORD))
_sig(user32.SetWindowDisplayAffinity, w.BOOL, w.HWND, w.DWORD)
_sig(user32.GetWindowLongPtrW, LRESULT, w.HWND, ctypes.c_int)
_sig(user32.SetWindowLongPtrW, LRESULT, w.HWND, ctypes.c_int, LRESULT)
_sig(kernel32.GetModuleHandleW, w.HMODULE, w.LPCWSTR)
_sig(kernel32.OpenProcess, w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
_sig(kernel32.CloseHandle, w.BOOL, w.HANDLE)
_sig(kernel32.QueryFullProcessImageNameW, w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
_sig(user32.GetWindowTextW, ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
_sig(user32.GetCursorPos, w.BOOL, ctypes.POINTER(w.POINT))
_sig(user32.WindowFromPoint, w.HWND, w.POINT)
_sig(user32.MapVirtualKeyW, w.UINT, w.UINT, w.UINT)
_sig(user32.VkKeyScanW, ctypes.c_short, w.WCHAR)
_sig(kernel32.GetCurrentProcess, w.HANDLE)
_sig(advapi32.OpenProcessToken, w.BOOL, w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE))
_sig(advapi32.GetTokenInformation, w.BOOL, w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD))
_sig(kernel32.CreateMutexW, w.HANDLE, w.LPVOID, w.BOOL, w.LPCWSTR)

KEYUP, UNICODE = 0x0002, 0x0004
VK_BACK, VK_TAB, VK_RETURN, VK_SHIFT, VK_CONTROL, VK_MENU = 0x08, 0x09, 0x0D, 0x10, 0x11, 0x12


# ---- typing --------------------------------------------------------------
def send(events):
    """events: (vk, scan, flags) tuples, delivered as one uninterrupted batch."""
    arr = (INPUT * len(events))()
    for slot, (vk, scan, flags) in zip(arr, events):
        slot.type = 1
        slot.u.ki = KEYBDINPUT(vk, scan, flags, 0, TAG)
    if user32.SendInput(len(events), arr, ctypes.sizeof(INPUT)) != len(events):
        raise OSError("Windows refused the keystroke (is the target running as administrator?)")


class Sender:
    def _tap(self, vk):
        # a Shift the user is holding would turn Enter or Tab into something else
        shifts = [k for k in (0xA0, 0xA1) if _down(k)]
        send([(k, 0, KEYUP) for k in shifts] + [(vk, 0, 0), (vk, 0, KEYUP)] + [(k, 0, 0) for k in shifts])

    def char(self, c):
        if c == "\t":
            return self._tap(VK_TAB)
        units = c.encode("utf-16-le", "surrogatepass")   # emoji are two units
        codes = [int.from_bytes(units[i:i + 2], "little") for i in range(0, len(units), 2)]
        send([(0, u, UNICODE) for u in codes] + [(0, u, UNICODE | KEYUP) for u in codes])

    def newline(self, soft):
        if soft:
            send([(VK_SHIFT, 0, 0), (VK_RETURN, 0, 0), (VK_RETURN, 0, KEYUP), (VK_SHIFT, 0, KEYUP)])
        else:
            self._tap(VK_RETURN)

    def backspace(self):
        self._tap(VK_BACK)


# ---- foreground window ---------------------------------------------------
_exe_cache = {}


def _exe_name(pid):
    if pid not in _exe_cache:
        name = ""
        h = kernel32.OpenProcess(0x1000, False, pid)
        if h:
            buf, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                name = os.path.basename(buf.value)
            kernel32.CloseHandle(h)
        if len(_exe_cache) > 200:
            _exe_cache.clear()
        _exe_cache[pid] = name
    return _exe_cache[pid]


def foreground():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None, "", False
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return hwnd, _exe_name(pid.value), pid.value == os.getpid()


def window_title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def clicked_window():
    """Top window under the mouse if a button went down since the last call, else None."""
    # every button must be read, reading clears its 'pressed since' bit
    if not any([user32.GetAsyncKeyState(b) & 0x8001 for b in (1, 2, 4, 5, 6)]):
        return None
    spot = w.POINT()
    user32.GetCursorPos(ctypes.byref(spot))
    return user32.GetAncestor(user32.WindowFromPoint(spot), 2)


def _elevated(process):
    token, value, n = w.HANDLE(), w.DWORD(), w.DWORD()
    if not advapi32.OpenProcessToken(process, 0x8, ctypes.byref(token)):
        return True                          # Windows will not even let us ask
    advapi32.GetTokenInformation(token, 20, ctypes.byref(value), 4, ctypes.byref(n))
    kernel32.CloseHandle(token)
    return bool(value.value)


def out_of_reach(hwnd):
    """True if the window runs as administrator and we do not: Windows drops our keys."""
    if _elevated(kernel32.GetCurrentProcess()):
        return False
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return True
    try:
        return _elevated(h)
    finally:
        kernel32.CloseHandle(h)


def keyboard_layout():
    """Which letters sit next to each other on this keyboard."""
    def scan(c):
        return user32.MapVirtualKeyW(user32.VkKeyScanW(c) & 0xFF, 0)
    if scan("a") == 0x10:
        return "AZERTY"
    return "QWERTZ" if scan("z") == 0x15 else "QWERTY"


# ---- window flags --------------------------------------------------------
def root_hwnd(widget_id):
    return user32.GetAncestor(widget_id, 2)


def hide_from_capture(hwnd, on):
    """Leave the window out of screenshots, recordings and screen shares."""
    return bool(user32.SetWindowDisplayAffinity(hwnd, 0x11 if on else 0))


def never_take_focus(hwnd):
    style = user32.GetWindowLongPtrW(hwnd, -20)
    user32.SetWindowLongPtrW(hwnd, -20, style | 0x08000000 | 0x80)  # NOACTIVATE, no taskbar button


def already_running(name="FakeWriter.single"):
    already_running.handle = kernel32.CreateMutexW(None, False, name)
    return ctypes.get_last_error() in (5, 183)       # 5: ours, but running as administrator


# ---- keyboard hook -------------------------------------------------------
HOTKEYS = {**{f"F{n}": 0x6F + n for n in range(1, 13)}, "Pause": 0x13, "ScrollLock": 0x91}


def key_kind(vk):
    """Only keys that write something drive the typing. Arrows, Esc, F-keys... pass."""
    if vk == VK_BACK:
        return "back"
    if vk == VK_RETURN:
        return "enter"
    if vk in (VK_TAB, 0x20, 0xDF, 0xE2) or 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A \
            or 0x60 <= vk <= 0x6F or vk in (0xC1, 0xC2, 0xE7) or 0xBA <= vk <= 0xC0 or 0xDB <= vk <= 0xDE:
        return "char"
    return None


NAVIGATION = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E}   # pages, Home, End, arrows, Ins, Del
MODIFIERS = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, *range(0xA0, 0xA6)}
HARMLESS = {ord("S"), ord("C"), 0xBB, 0xBD, 0x6B, 0x6D, 0x60}                 # save, copy, zoom
ELSEWHERE = {0x72, 0x75, 0x79, 0x5D}         # F3, F6, F10 and Menu move the focus


def _down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def shortcut_held():
    """Ctrl, Alt or Win is down: a key sent now would be a shortcut."""
    return any(_down(k) for k in (VK_CONTROL, VK_MENU, 0x5B, 0x5C))


class KeyboardHook:
    """on_hotkey(name) gets 'main', 'finish' or 'stop'. The stop itself happens right here."""

    def __init__(self, engine, on_hotkey, hotkey="F7"):
        self.engine, self.on_hotkey = engine, on_hotkey
        self.hotkey = hotkey
        self._held = set()     # keys whose press we hid; hide repeats and release too
        self._alt_alone = False
        self._proc = HOOKPROC(self._callback)
        self._ready = threading.Event()
        self._thread_id = self._handle = None

    def start(self):
        threading.Thread(target=self._loop, name="keyboard-hook", daemon=True).start()
        self._ready.wait(5)
        if not self._handle:
            raise OSError("Could not install the keyboard hook")

    def stop(self):
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)

    def _loop(self):
        self._thread_id = kernel32.GetCurrentThreadId()
        self._handle = user32.SetWindowsHookExW(13, self._proc, kernel32.GetModuleHandleW(None), 0)
        self._ready.set()
        msg = w.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        if self._handle:
            user32.UnhookWindowsHookEx(self._handle)

    def _callback(self, code, wparam, lparam):
        if code == 0:
            k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            try:
                if k.dwExtraInfo != TAG and self.handle(k.vkCode, wparam in (0x100, 0x104)):
                    return 1
            except Exception as e:           # a bug here must never lock the keyboard
                self.engine.notice = repr(e)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def handle(self, vk, down):
        if not down:
            if vk in (0x12, 0xA4, 0xA5) and self._alt_alone:
                self._alt_alone = False
                self.engine.on_move()        # Alt by itself opens the menu bar
            if vk in self._held:
                self._held.discard(vk)
                return True
            return False
        if vk in self._held:
            return True                      # auto-repeat of a hidden press
        ctrl, alt = _down(VK_CONTROL), _down(VK_MENU)
        self._alt_alone = vk in (0x12, 0xA4, 0xA5) and not ctrl
        if vk == HOTKEYS.get(self.hotkey) or (vk == 0x03 and self.hotkey == "Pause"):
            if alt:
                return False
            self._held.add(vk)
            if ctrl:
                self.engine.pause("Stopped. The keyboard is yours.")
                self.on_hotkey("stop")
            else:
                self.on_hotkey("finish" if _down(VK_SHIFT) else "main")
            return True
        shortcut = vk not in MODIFIERS and (
            (ctrl and not alt and vk not in HARMLESS) or (alt and not ctrl and vk not in (VK_TAB, 0x1B)))
        if vk in NAVIGATION or vk in ELSEWHERE or shortcut:
            self.engine.on_move()
            return False
        kind = key_kind(vk)
        if not kind or _down(0x5B) or _down(0x5C) or ctrl != alt:
            return False                     # Ctrl+Alt together is AltGr: still typing
        if self.engine.on_key(kind):
            self._held.add(vk)
            return True
        return False
