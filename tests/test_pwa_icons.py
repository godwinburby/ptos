"""PWA / web icon: manifest, files on disk, HTML links and artwork colours.

The web icon must match the Android launcher icon (four coloured tiles on a
blue gradient). The colour checks fail for the old "P in a circle" logo and for
a washed-out redraw, so a hand-drawn replacement cannot slip through.

Standard library only (no Pillow): the PNGs are decoded with zlib.
"""
import json
import re
import struct
import zlib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "web_static"

# Tile colours from the Android adaptive icon (ptos_icon_foreground.xml):
CALENDAR = (0xDD, 0xF3, 0xFF)   # pale blue
CHECKLIST = (0xFF, 0xD6, 0x5B)  # yellow
FOLDER = (0xDC, 0xCB, 0xFF)     # lavender
CHART = (0x8C, 0xF0, 0xC2)      # mint
BG_START = (0x07, 0x1A, 0x4A)   # top-left of the background gradient


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


@lru_cache(maxsize=None)
def _read_png(name):
    """Return (width, height, bytes_per_pixel, rows) for an 8-bit RGB/RGBA PNG."""
    data = (STATIC / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{name} is not a PNG"
    pos, idat, ihdr = 8, b"", None
    while pos < len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif ctype == b"IDAT":
            idat += body
    width, height, depth, ctype, _, _, interlace = ihdr
    assert depth == 8 and interlace == 0 and ctype in (2, 6), (
        f"{name}: expected 8-bit non-interlaced RGB/RGBA, got "
        f"depth={depth} colour_type={ctype} interlace={interlace}")
    bpp = 3 if ctype == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(idat)
    rows, prev = [], bytearray(stride)
    for y in range(height):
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
    return width, height, bpp, rows


def _pixel(name, fx, fy):
    w, h, bpp, rows = _read_png(name)
    x, y = min(int(w * fx), w - 1), min(int(h * fy), h - 1)
    px = rows[y][x * bpp:x * bpp + bpp]
    return tuple(px[:3]), (px[3] if bpp == 4 else 255)


def _close(actual, expected, tol=8):
    return all(abs(a - e) <= tol for a, e in zip(actual, expected))


def _png_size(name):
    w, h, _, _ = _read_png(name)
    return w, h


def _manifest_icons():
    manifest = json.loads((STATIC / "manifest.json").read_text(encoding="utf-8"))
    return manifest["icons"]


def test_manifest_lists_192_512_and_maskable():
    icons = _manifest_icons()
    got = {(i["sizes"], i.get("purpose", "any")) for i in icons}
    assert ("192x192", "any") in got
    assert ("512x512", "any") in got
    assert ("512x512", "maskable") in got


def test_manifest_icon_files_exist_with_declared_size():
    for icon in _manifest_icons():
        name = icon["src"].rsplit("/", 1)[-1]
        assert (STATIC / name).is_file(), f"manifest points to missing {name}"
        w, h = _png_size(name)
        assert f"{w}x{h}" == icon["sizes"], f"{name} is {w}x{h}, manifest says {icon['sizes']}"


def test_base_html_icon_links_resolve_to_real_files():
    html = (ROOT / "web_templates" / "base.html").read_text(encoding="utf-8")
    links = re.findall(
        r'<link rel="(icon|apple-touch-icon)" href="\{\{ av\(\'/static/([^\']+)\'\) \}\}"', html)
    rels = {rel for rel, _ in links}
    assert rels == {"icon", "apple-touch-icon"}, f"missing icon links, found {rels}"
    for rel, name in links:
        assert (STATIC / name).is_file(), f"base.html {rel} link points to missing {name}"
    apple = [n for r, n in links if r == "apple-touch-icon"][0]
    assert _png_size(apple) == (180, 180)


def test_icon_artwork_matches_android_tile_colours():
    # Centres of the four tiles (calendar, checklist / folder, chart) and the
    # top-left corner of the gradient, sampled at fractions so it works at any size.
    for name in ("icon-512.png", "icon-192.png", "icon-512-maskable.png", "apple-touch-icon.png"):
        assert _close(_pixel(name, .29, .29)[0], CALENDAR), f"{name}: calendar tile colour"
        assert _close(_pixel(name, .53, .29)[0], CHECKLIST), f"{name}: checklist tile colour"
        assert _close(_pixel(name, .29, .53)[0], FOLDER), f"{name}: folder tile colour"
        assert _close(_pixel(name, .53, .53)[0], CHART), f"{name}: chart tile colour"
        assert _close(_pixel(name, .02, .02)[0], BG_START, tol=12), f"{name}: background gradient start"


def test_maskable_and_apple_icons_are_opaque_full_bleed():
    # A maskable icon must fill the whole square; iOS rejects transparency.
    for name in ("icon-512-maskable.png", "apple-touch-icon.png"):
        for fx, fy in ((0.0, 0.0), (0.99, 0.0), (0.0, 0.99), (0.99, 0.99)):
            rgb, alpha = _pixel(name, fx, fy)
            assert alpha == 255, f"{name}: corner ({fx},{fy}) is transparent"
            assert max(rgb) < 160, f"{name}: corner ({fx},{fy}) is not the blue gradient background: {rgb}"


def test_svg_source_present_with_artwork_colours():
    svg = (STATIC / "icon-source.svg").read_text(encoding="utf-8").upper()
    for colour in ("#DDF3FF", "#FFD65B", "#DCCBFF", "#8CF0C2", "#071A4A"):
        assert colour in svg, f"icon-source.svg is missing {colour}"
