"""Probe our own windows without input injection or storing a desktop capture."""

import ctypes as c
from ctypes import wintypes as w
import sys

user = c.windll.user32
user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
hwnd, panel, x, y, below = map(int, sys.argv[1:])
affinity = w.DWORD()
ok = user.GetWindowDisplayAffinity(hwnd, c.byref(affinity))
assert ok and affinity.value == 0x11, (ok, affinity.value, user.GetWindowLongW(hwnd, -20))
style = user.GetWindowLongW(hwnd, -20)
assert bool(style & 0x20) != bool(panel), "unexpected WS_EX_TRANSPARENT"
hit = user.WindowFromPoint(w.POINT(x, y))
print("Windows returned a hit target", bool(hit), "foreground present", bool(user.GetForegroundWindow()))
assert (user.GetAncestor(hit, 2) == hwnd) == bool(panel), "wrong native hit target"
print("WDA_EXCLUDEFROMCAPTURE, mouse", "on panel" if panel else "passes through")
if panel:
    assert style & 0x08000000, "panel lacks WS_EX_NOACTIVATE"
    assert user.GetForegroundWindow() != hwnd
    rect = w.RECT()
    assert user.GetWindowRect(hwnd, c.byref(rect))
    width, height = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
    samples = [(i, j) for i in range(0, width, 43) for j in range(0, height, 41)]
    samples += [(rect.left-1, y), (rect.right, y), (x, rect.top-1), (x, rect.bottom)]
    count = 0
    for i, j in samples:
        if rect.left <= i < rect.right and rect.top <= j < rect.bottom:
            continue
        assert user.GetAncestor(user.WindowFromPoint(w.POINT(i, j)), 2) != hwnd
        count += 1
    print(count, "outside points passed, including all four edges")
if below:
    swatch = w.RECT()
    assert user.GetWindowRect(below, c.byref(swatch))
    assert user.GetAncestor(hit, 2) == below, ("swatch covered or off point", x, y,
        swatch.left, swatch.top, swatch.right, swatch.bottom, bool(user.IsWindowVisible(below)))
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
