"""Rebuild biointel.ico so the Windows build tools can read it.

The icon shipped with the project held seven entries and every one of them
was PNG-compressed. Windows itself reads that, which is why the icon looks
right in Explorer, but two of the build tools do not:

* Inno Setup's ``SetupIconFile`` rejects it, which is the "invalid icon"
  the compiler reports and the reason an installer build stops before it
  writes anything.
* PyInstaller writes the icon into the executable's resources itself and
  wants an uncompressed entry to do it.

So every entry here is written uncompressed, the 256 pixel one included.
That costs about 250 KB over a PNG-compressed file, which is nothing beside
being certain both tools can read it.
"""
import struct
import sys
from pathlib import Path

from PIL import Image

#: 16 for the taskbar, 32 and 48 for Alt-Tab and thumbnails, 256 for the
#: large-icon view in Explorer; the rest are the sizes Windows scales from.
#: tests/test_app_icon.py requires 16, 32, 48 and 256.
SIZES = (16, 24, 32, 48, 64, 128, 256)


def build(source: Path, target: Path) -> None:
    image = Image.open(source).convert("RGBA")
    if image.width != image.height:
        side = min(image.width, image.height)
        left = (image.width - side) // 2
        top = (image.height - side) // 2
        image = image.crop((left, top, left + side, top + side))

    # Pillow 10 and later default to PNG entries at every size, which is
    # the thing that broke the build in the first place, so the format is
    # asked for explicitly rather than left to the default.
    image.save(target, format="ICO", bitmap_format="bmp",
               sizes=[(s, s) for s in SIZES])

    check(target)


def check(path: Path) -> None:
    raw = path.read_bytes()
    reserved, kind, count = struct.unpack("<HHH", raw[:6])
    if reserved or kind != 1 or not count:
        raise SystemExit(f"{path} is not an icon file")
    png = []
    for index in range(count):
        entry = raw[6 + index * 16:22 + index * 16]
        width, height, *_rest, size, offset = struct.unpack("<BBBBHHII", entry)
        is_png = raw[offset:offset + 8] == b"\x89PNG\r\n\x1a\x0a"
        side = width or 256
        if is_png:
            png.append(side)
        print(f"  {side:>3}x{side:<3} {size:>7} bytes  "
              f"{'PNG' if is_png else 'BMP'}")
    if png:
        raise SystemExit(
            f"{path}: sizes {png} are PNG-compressed; Inno Setup will "
            f"refuse the file")
    for needed in (16, 32, 48, 256):
        if not any((struct.unpack("<BBBBHHII",
                                  raw[6 + i * 16:22 + i * 16])[0] or 256) == needed
                   for i in range(count)):
            raise SystemExit(f"{path}: no {needed}px image; Windows needs it")
    print(f"{path}: {count} entries, readable by Inno Setup and PyInstaller")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: make_icon.py <source.png> <target.ico>")
    build(Path(sys.argv[1]), Path(sys.argv[2]))
