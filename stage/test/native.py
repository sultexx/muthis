"""Probe our own windows without input injection or storing a desktop capture."""

import ctypes as c
from ctypes import wintypes as w
import sys

user = c.windll.user32
user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
hwnd, panel, x, y, below = map(int, sys.argv[1:])
affinity = w.DWORD()
assert user.GetWindowDisplayAffinity(hwnd, c.byref(affinity)) and affinity.value == 0x11
style = user.GetWindowLongW(hwnd, -20)
assert bool(style & 0x20) != bool(panel), "unexpected WS_EX_TRANSPARENT"
hit = user.WindowFromPoint(w.POINT(x, y))
assert (user.GetAncestor(hit, 2) == hwnd) == bool(panel), "wrong native hit target"
print("WDA_EXCLUDEFROMCAPTURE, mouse", "on panel" if panel else "passes through")
if below:
    assert user.GetAncestor(hit, 2) == below
    rect = w.RECT()
    assert user.GetWindowRect(hwnd, c.byref(rect))
    assert (rect.left, rect.top, rect.right, rect.bottom) == (0, 0, user.GetSystemMetrics(0), user.GetSystemMetrics(1))
    # Same operation as mss. Read just one pixel of the known test swatch, never the desktop.
    gdi = c.windll.gdi32
    src = user.GetDC(0)
    dest = gdi.CreateCompatibleDC(src)
    bmp = gdi.CreateCompatibleBitmap(src, 1, 1)
    old = gdi.SelectObject(dest, bmp)
    try:
        assert gdi.BitBlt(dest, 0, 0, 1, 1, src, x, y, 0x40CC0020)
        assert gdi.GetPixel(dest, 0, 0) == 0x997711, "test swatch missing from capture"
        print("GDI saw only the underlying swatch")
    finally:
        gdi.SelectObject(dest, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(dest)
        user.ReleaseDC(0, src)
