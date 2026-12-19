"""Desktop app icon: ptos-icon.ico is the single desktop icon source.

The window icon, the packaged exe icon and the system-tray icon must all come
from ptos-icon.ico (same four-tile artwork as the Android and web icons). The
old icon.ico and the hand-drawn "P in a compass" artwork must be gone, so they
cannot be reused by mistake.

Standard library only (no Pillow): the ICO directory and its PNG frames are
parsed with struct and zlib.
"""
import re
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICO = ROOT / "ptos-icon.ico"

CALENDAR = (0xDD, 0xF3, 0xFF)
CHECKLIST = (0xFF, 0xD6, 0x5B)
FOLDER = (0xDC, 0xCB, 0xFF)
CHART = (0x8C, 0xF0, 0xC2)


def _ico_frames():
    data = ICO.read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1), "ptos-icon.ico is not an ICO file"
    frames = {}
    for i in range(count):
        w, h, _cc, _res, _planes, bpp, size, offset = struct.unpack(
            "<BBBBHHII", data[6 + 16 * i:22 + 16 * i])
        w, h = w or 256, h or 256
        frames[w] = (h, bpp, data[offset:offset + size])
    return frames


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _decode_png(png):
    """Decode an 8-bit RGBA/RGB non-interlaced PNG -> (w, h, bpp, rows)."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n", "frame is not PNG-compressed"
    pos, idat, ihdr = 8, b"", None
    while pos < len(png):
        length, ctype = struct.unpack(">I4s", png[pos:pos + 8])
        body = png[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif ctype == b"IDAT":
            idat += body
    w, h, depth, ctype, _, _, interlace = ihdr
    assert depth == 8 and interlace == 0 and ctype in (2, 6)
    bpp = 3 if ctype == 2 else 4
    stride = w * bpp
    raw = zlib.decompress(idat)
    rows, prev = [], bytearray(stride)
    for y in range(h):
        ft = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            left = line[i - bpp] if i >= bpp else 0
            up = prev[i]
            upleft = prev[i - bpp] if i >= bpp else 0
            if ft == 1:
                line[i] = (line[i] + left) & 255
            elif ft == 2:
                line[i] = (line[i] + up) & 255
            elif ft == 3:
                line[i] = (line[i] + ((left + up) >> 1)) & 255
            elif ft == 4:
                line[i] = (line[i] + _paeth(left, up, upleft)) & 255
        rows.append(line)
        prev = line
    return w, h, bpp, rows


def _px(rows, bpp, w, h, fx, fy):
    x, y = min(int(w * fx), w - 1), min(int(h * fy), h - 1)
    px = rows[y][x * bpp:x * bpp + bpp]
    return tuple(px[:3]), (px[3] if bpp == 4 else 255)


def _close(a, b, tol=8):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_ico_has_the_sizes_windows_needs():
    frames = _ico_frames()
    for size in (16, 24, 32, 48, 64, 128, 256):
        assert size in frames, f"ptos-icon.ico has no {size}x{size} frame"
        assert frames[size][0] == size, f"{size}px frame is not square"
        assert frames[size][1] == 32, f"{size}px frame is not 32-bit (needs alpha)"


def test_ico_artwork_matches_android_tile_colours_and_is_transparent_at_corners():
    height, _bpp, png = _ico_frames()[256]
    w, h, bpp, rows = _decode_png(png)
    assert (w, h) == (256, 256) and bpp == 4
    # Sample just inside the top-left corner of each tile (clear of the glyphs).
    # The tiles span 0.16-0.48 and 0.52-0.84 of the frame in this icon.
    assert _close(_px(rows, bpp, w, h, .20, .20)[0], CALENDAR), "calendar tile colour"
    assert _close(_px(rows, bpp, w, h, .56, .20)[0], CHECKLIST), "checklist tile colour"
    assert _close(_px(rows, bpp, w, h, .20, .56)[0], FOLDER), "folder tile colour"
    assert _close(_px(rows, bpp, w, h, .56, .56)[0], CHART), "chart tile colour"
    assert _px(rows, bpp, w, h, 0.0, 0.0)[1] == 0, "rounded-square corner should be transparent"


def test_old_icon_artwork_is_gone():
    assert not (ROOT / "icon.ico").exists(), "old icon.ico must be removed"
    assert not (ROOT / "web_static" / "compass.svg").exists(), "old compass.svg must be removed"


def test_desktop_app_uses_ptos_icon_for_window_and_tray():
    src = (ROOT / "desktop_app.py").read_text(encoding="utf-8")
    assert '"ptos-icon.ico"' in src
    assert not re.search(r'(?<![\w-])icon\.ico', src), "desktop_app.py still references icon.ico"
    assert "ImageDraw" not in src, "tray icon must be loaded from ptos-icon.ico, not hand-drawn"
    assert "_make_image" in src and "_icon_path()" in src.split("def _make_image", 1)[1].split("def _open", 1)[0]


def test_pyinstaller_spec_packages_and_uses_ptos_icon():
    spec = (ROOT / "ptos.spec").read_text(encoding="utf-8")
    assert re.search(r'\(\s*"ptos-icon\.ico"\s*,\s*"\."\s*\)', spec), "ptos-icon.ico must be bundled next to the exe"
    assert 'icon="ptos-icon.ico"' in spec, "the exe icon must be ptos-icon.ico (no silent fallback)"
    assert not re.search(r'(?<![\w-])icon\.ico', spec)


def test_no_other_file_still_references_the_old_icon_name():
    skip = {".git", "node_modules", "__pycache__", ".pytest_cache", "docs"}  # docs may mention history
    pattern = re.compile(r'(?<![\w-])icon\.ico')
    for path in ROOT.rglob("*"):
        if (not path.is_file() or skip & set(path.parts) or path.name == "CHANGELOG.md"
                or path.name == "test_desktop_icon.py"
                or path.suffix.lower() not in {".py", ".spec", ".md", ".bat", ".cmd", ".ps1",
                                               ".sh", ".yml", ".yaml", ".toml", ".txt", ".html", ".js"}):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        assert not pattern.search(text), f"{path.relative_to(ROOT)} still references icon.ico"
