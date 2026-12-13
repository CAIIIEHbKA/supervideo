import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
from PIL import Image, ImageDraw, ImageFont
from engine.probe import probe
from engine.preview import generate_preview
from engine.recommend import suggest

v = probe("dark_test.mp4")
rec = suggest(v)
print(f"luma={v.luma} is_dark={v.is_dark} bpp={v.bit_per_pixel:.3f}")
print("notes:", " | ".join(v.notes))
bal = rec["presets"]["Сбалансированный"]
print("auto denoise:", bal.denoise, "deblock:", bal.deblock)

# вариант A: авто-настройки; вариант B: как при старом слабом шумодаве
ra = generate_preview("dark_test.mp4", bal, t=1.0)
weak = bal.presets_copy()
weak.denoise = 1
weak.deblock = False
rb = generate_preview("dark.mp4" if False else "dark_test.mp4", weak, t=1.0)

FONT = ImageFont.truetype("arial.ttf", 22)
a = Image.open(ra["after"]).convert("RGB")
b = Image.open(rb["after"]).convert("RGB")
src = Image.open(ra["before"]).convert("RGB")
box = (0, 0, 240, 240)      # в исходных координатах (после апскейла ×2 это 480×480)
ca = src.crop(box).resize((480, 480), Image.NEAREST)
cb = b.crop((0, 0, 480, 480))
cc = a.crop((0, 0, 480, 480))
canvas = Image.new("RGB", (1460, 520), (20, 20, 20))
canvas.paste(ca, (0, 40)); canvas.paste(cb, (490, 40)); canvas.paste(cc, (980, 40))
d = ImageDraw.Draw(canvas)
d.text((10, 8), "БЫЛО (тёмная сцена)", font=FONT, fill=(255, 209, 102))
d.text((500, 8), "шумодав Слабый", font=FONT, fill=(255, 130, 130))
d.text((990, 8), "АВТО: шумодав Сильный", font=FONT, fill=(102, 255, 178))
canvas.save("compare_dark.jpg", quality=93)
print("saved compare_dark.jpg")
