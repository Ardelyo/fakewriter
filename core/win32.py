"""The Windows side: keyboard hook, key injection, foreground window, window flags."""
import ctypes
import os
import threading
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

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
        send([(vk, 0, 0), (vk, 0, KEYUP)])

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
    return ctypes.get_last_error() == 183


# ---- keyboard hook -------------------------------------------------------
HOTKEYS = {**{f"F{n}": 0x6F + n for n in range(1, 13)}, "Pause": 0x13, "ScrollLock": 0x91}


def key_kind(vk):
    """Only keys that write something drive the typing. Arrows, Esc, F-keys... pass."""
    if vk == VK_BACK:
        return "back"
    if vk == VK_RETURN:
        return "enter"
    if vk in (VK_TAB, 0x20, 0xDF, 0xE2) or 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A \
            or 0x60 <= vk <= 0x6F or 0xBA <= vk <= 0xC0 or 0xDB <= vk <= 0xDE:
        return "char"
    return None


def _down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


class KeyboardHook:
    """on_hotkey(modifier) gets '', 'shift' or 'ctrl'."""

    def __init__(self, engine, on_hotkey, hotkey="F12"):
        self.engine, self.on_hotkey = engine, on_hotkey
        self.hotkey = hotkey
        self._held = set()     # keys whose press we hid; hide repeats and release too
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
                self.engine.error = repr(e)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def handle(self, vk, down):
        if not down:
            if vk in self._held:
                self._held.discard(vk)
                return True
            return False
        if vk in self._held:
            return True                      # auto-repeat of a hidden press
        ctrl, alt = _down(VK_CONTROL), _down(VK_MENU)
        if vk == HOTKEYS.get(self.hotkey) or (vk == 0x03 and self.hotkey == "Pause"):
            if alt:
                return False
            self._held.add(vk)
            self.on_hotkey("ctrl" if ctrl else "shift" if _down(VK_SHIFT) else "")
            return True
        kind = key_kind(vk)
        if not kind or _down(0x5B) or _down(0x5C) or ctrl != alt:
            return False                     # Ctrl+Alt together is AltGr: still typing
        if self.engine.on_key(kind):
            self._held.add(vk)
            return True
        return False
