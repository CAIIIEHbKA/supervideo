# -*- coding: utf-8 -*-
"""Картинки мастера установки SuperVideo (Inno Setup 6.7, PNG высокого DPI).

Inno 6.7 умеет PNG с прозрачностью и сам масштабирует картинку под DPI,
поэтому рисуем в 2x (328x628 и 110x110) и с 4-кратным сглаживанием:
раньше фон и кружок рисовались сразу в 164x314 без сглаживания — отсюда
рваные края и «размытая» иконка в установщике.
"""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from make_icons import render_vector

ROOT = Path(__file__).parent.parent
OUT = ROOT / "branding"
ISS = ROOT / "installer.iss"

LOGICAL_W, LOGICAL_H = 164, 314
SCALE = 4                      # рисуем 656x1256, уменьшаем до 2x
OUT_SCALE = 2                  # отдаём 328x628

BG_TOP = (11, 15, 25)
BG_BOTTOM = (30, 38, 54)
TITLE = (248, 250, 252)
SUBTITLE = (147, 197, 253)
VERSION = (148, 163, 184)
ACCENT = (59, 130, 246)

FONT_DIR = Path(r"C:\Windows\Fonts")


def version_from_installer() -> str:
    try:
        text = ISS.read_text(encoding="utf-8-sig")
    except OSError:
        return "1.0.1"
    match = re.search(r'#define\s+MyAppVersion\s+"([^"]+)"', text)
    return match.group(1) if match else "1.0.1"


def font(name: str, px: float) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(str(FONT_DIR / name), int(round(px)))
    except OSError:
        return ImageFont.load_default()


def gradient(width: int, height: int) -> Image.Image:
    stripe = Image.new("RGB", (1, height))
    for y in range(height):
        t = y / max(1, height - 1)
        stripe.putpixel((0, y), tuple(
            int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3)))
    return stripe.resize((width, height), Image.BILINEAR)


def draw_wizard() -> None:
    width, height = LOGICAL_W * SCALE, LOGICAL_H * SCALE
    canvas = gradient(width, height).convert("RGBA")

    # Мягкое синее свечение за иконкой
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx = width // 2
    gd.ellipse([cx - 110 * SCALE, 60 * SCALE, cx + 110 * SCALE, 240 * SCALE],
               fill=(59, 130, 246, 46))
    glow = glow.filter(ImageFilter.GaussianBlur(26 * SCALE))
    canvas = Image.alpha_composite(canvas, glow)

    # Иконка с тенью
    icon_size = 96 * SCALE
    icon = render_vector(icon_size)
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sx = (width - icon_size) // 2
    sy = (118 * SCALE) - icon_size // 2
    sd.ellipse([sx + 8 * SCALE, sy + icon_size - 12 * SCALE,
                sx + icon_size - 8 * SCALE, sy + icon_size + 2 * SCALE],
               fill=(0, 0, 0, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(7 * SCALE))
    canvas = Image.alpha_composite(canvas, shadow)
    canvas.alpha_composite(icon, (sx, sy))

    draw = ImageDraw.Draw(canvas)
    title_font = font("segoeuib.ttf", 21 * SCALE)
    subtitle_font = font("segoeui.ttf", 11.5 * SCALE)
    version_font = font("segoeuil.ttf", 9.5 * SCALE)

    draw.text((width // 2, 196 * SCALE), "SuperVideo",
              font=title_font, fill=TITLE, anchor="mm")
    draw.text((width // 2, 219 * SCALE), "AI-улучшение видео",
              font=subtitle_font, fill=SUBTITLE, anchor="mm")

    # Тонкая линия-акцент
    line_w = int(92 * SCALE)
    draw.rounded_rectangle(
        [width // 2 - line_w // 2, 243 * SCALE,
         width // 2 + line_w // 2, 244.5 * SCALE],
        radius=SCALE, fill=ACCENT + (150,))

    draw.text((width // 2, 268 * SCALE), f"версия {version_from_installer()}",
              font=version_font, fill=VERSION, anchor="mm")

    # Уменьшаем до 2x — это и есть сглаживание
    result = canvas.resize((LOGICAL_W * OUT_SCALE, LOGICAL_H * OUT_SCALE),
                           Image.LANCZOS).convert("RGB")
    result.save(OUT / "wizard_image.png", "PNG", optimize=True)
    print(f"wizard_image.png OK ({result.width}x{result.height})")


def draw_small() -> None:
    """Квадратная прозрачная иконка для шапки мастера.

    Inno 6.7 отводит под неё 58x58 при 100% DPI и НЕ уменьшает большие
    картинки — 110x110 обрезалось справа.
    """
    size = 55 * SCALE
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    icon = render_vector(size)
    canvas.alpha_composite(icon, (0, 0))
    result = canvas.resize((58, 58), Image.LANCZOS)
    result.save(OUT / "wizard_small.png", "PNG", optimize=True)
    print(f"wizard_small.png OK ({result.width}x{result.height})")


if __name__ == "__main__":
    print("Генерация картинок установщика…")
    draw_wizard()
    draw_small()
    print("Готово:", OUT)
