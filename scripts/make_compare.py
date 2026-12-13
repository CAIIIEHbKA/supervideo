import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
from PIL import Image, ImageDraw, ImageFont

FONT = ImageFont.truetype("arial.ttf", 26)


def hstack_labelled(left, right, label_l, label_r, out, upscale_left=None):
    a = Image.open(left).convert("RGB")
    b = Image.open(right).convert("RGB")
    if upscale_left:
        a = a.resize(upscale_left, Image.LANCZOS)
    h = max(a.height, b.height)
    if a.height != h:
        a = a.resize((int(a.width * h / a.height), h), Image.LANCZOS)
    if b.height != h:
        b = b.resize((int(b.width * h / b.height), h), Image.LANCZOS)
    canvas = Image.new("RGB", (a.width + b.width, h + 40), (20, 20, 20))
    canvas.paste(a, (0, 40))
    canvas.paste(b, (a.width, 40))
    d = ImageDraw.Draw(canvas)
    d.text((14, 8), label_l, font=FONT, fill=(255, 209, 102))
    d.text((a.width + 14, 8), label_r, font=FONT, fill=(102, 255, 178))
    canvas.save(out, quality=92)
    print("saved", out)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "video"
    if mode == "face":
        hstack_labelled("tools/lena.jpg", "lena_gfpgan.png",
                        "ДО (битый jpg)", "ПОСЛЕ GFPGAN", "compare_faces.jpg")
    else:
        hstack_labelled(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5],
                        sys.argv[6], upscale_left=(960, 720))
