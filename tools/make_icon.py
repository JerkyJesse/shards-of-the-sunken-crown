"""Generate icon.ico (PNG-in-ICO) from the procedural game icon."""
import io
import os
import struct
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))
from rpg import assets  # noqa: E402

entries = []
for size in (16, 32, 48, 256):
    img = pygame.transform.scale(assets.icon(), (size, size))
    buf = io.BytesIO()
    pygame.image.save(img, buf, "icon.png")
    entries.append((size, buf.getvalue()))

header = struct.pack("<HHH", 0, 1, len(entries))
offset = 6 + 16 * len(entries)
dirs = b""
data = b""
for size, png in entries:
    dim = 0 if size >= 256 else size
    dirs += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(data))
    data += png
with open(os.path.join(ROOT, "icon.ico"), "wb") as f:
    f.write(header + dirs + data)
print("icon.ico written")
