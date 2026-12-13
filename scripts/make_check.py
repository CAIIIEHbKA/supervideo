import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw, ImageFont

pdir = sorted(Path("work").glob("preview_*"))[-1]
b = Image.open(pdir / "before.png").convert("RGB")
a = Image.open(pdir / "after.png").convert("RGB")
print("before", b.size, "after", a.size)

# зум-квадруполь: один и тот же тёмный участок стены x4
k = a.width / b.width
box = (30, 40, 190, 200)                       # тёмная зона слева (стена/тень)
cb = b.crop(box).resize((640, 640), Image.NEAREST)
ca = a.crop((int(box[0] * k), int(box[1] * k),
             int(box[2] * k), int(box[3] * k))).resize((640, 640), Image.LANCZOS)
F = ImageFont.truetype("arial.ttf", 22)
canvas = Image.new("RGB", (1290, 680), (20, 20, 20))
canvas.paste(cb, (0, 40)); canvas.paste(ca, (650, 40))
d = ImageDraw.Draw(canvas)
d.text((8, 8), "ДО (фильтры, без AI)", font=F, fill=(255, 209, 102))
d.text((658, 8), "ПОСЛЕ (AI x4 + lanczos) — новой схемой", font=F, fill=(102, 255, 178))
canvas.save("check_native_x4.png")
print("saved check_native_x4.png", pdir)
