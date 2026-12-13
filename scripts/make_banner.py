# -*- coding: utf-8 -*-
"""Generate the README banner (docs/screenshots/banner.png)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots" / "banner.png"
FONTS = Path(r"C:\Windows\Fonts")

WIDTH, HEIGHT = 1280, 400


def font(name: str, size: int):
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        return ImageFont.load_default()


def gradient(width: int, height: int, top: tuple[int, int, int],
             bottom: tuple[int, int, int]) -> Image.Image:
    strip = Image.new("RGB", (1, height))
    for y in range(height):
        t = y / max(1, height - 1)
        strip.putpixel((0, y), tuple(
            int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return strip.resize((width, height), Image.BILINEAR)


def main() -> None:
    image = gradient(WIDTH, HEIGHT, (11, 15, 25), (30, 38, 54)).convert("RGBA")

    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow)
    draw.ellipse([-160, -220, 620, 560], fill=(59, 130, 246, 40))
    draw.ellipse([880, 120, 1500, 740], fill=(37, 99, 235, 34))
    image = Image.alpha_composite(image, glow.filter(ImageFilter.GaussianBlur(90)))

    icon = Image.open(ROOT / "branding" / "icon_256.png").convert("RGBA")
    icon = icon.resize((232, 232), Image.LANCZOS)
    shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse([96, 120, 300, 324], fill=(0, 0, 0, 110))
    image = Image.alpha_composite(image, shadow.filter(ImageFilter.GaussianBlur(18)))
    image.alpha_composite(icon, (80, 92))

    draw = ImageDraw.Draw(image)
    draw.text((360, 132), "SuperVideo", font=font("segoeuib.ttf", 72),
              fill=(248, 250, 252), anchor="lm")
    draw.text((362, 210), "AI-улучшение домашних видео",
              font=font("segoeui.ttf", 30), fill=(147, 197, 253), anchor="lm")
    draw.text((362, 268), "4K апскейл  ·  плавность  ·  лица  ·  шумодав",
              font=font("segoeui.ttf", 21), fill=(148, 163, 184), anchor="lm")

    pill = (362, 302, 760, 350)
    draw.rounded_rectangle(pill, radius=24, fill=(37, 99, 235, 225))
    draw.text(((pill[0] + pill[2]) // 2, (pill[1] + pill[3]) // 2),
              "Windows 10/11  ·  NVIDIA GPU  ·  без Python",
              font=font("segoeui.ttf", 17),
              fill=(255, 255, 255), anchor="mm")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(OUT, "PNG", optimize=True)
    print("saved", OUT, image.size)


if __name__ == "__main__":
    main()
