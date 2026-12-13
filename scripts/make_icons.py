# -*- coding: utf-8 -*-
"""Генерация иконок SuperVideo: PNG во всех размерах и многоразмерный .ico.

Раньше .ico собирался из картинки 16x16, и Windows растягивала её на 256px —
отсюда «размазанная» иконка в проводнике, на панели задач и в установщике.
Теперь каждая сторона рисуется отдельно (вектор для крупных, упрощённый
рисунок для 16–32 px) и пакуется в .ico: DIB-кадры для 16–128 (их понимают
все программы), PNG — для 256.
"""
from __future__ import annotations

import io
import struct
from pathlib import Path

from PIL import Image, ImageDraw

try:
    import cairosvg
    HAS_CAIRO = True
except (ImportError, OSError):  # pragma: no cover
    HAS_CAIRO = False

ROOT = Path(__file__).parent.parent
SVG = ROOT / "branding" / "logo.svg"
OUT = ROOT / "branding"

# Размеры, которые реально просит Windows: список, меню, панель задач, Alt+Tab,
# крупные значки проводника и 256 для «плиток».
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]

BLUE_TOP = (37, 99, 235)
BLUE_BOTTOM = (59, 130, 246)


def _gradient(size: int) -> Image.Image:
    """Вертикальный градиент синий → светло-синий (как в логотипе)."""
    small = Image.new("RGB", (1, 2))
    small.putpixel((0, 0), BLUE_TOP)
    small.putpixel((0, 1), BLUE_BOTTOM)
    return small.resize((size, size), Image.BILINEAR)


def render_bold(size: int, scale: int = 8) -> Image.Image:
    """Упрощённая крупная иконка для 16–32 px: круг + кадр + play.

    Мелкие детали (звёздочки, тонкие линии) на 16 px превращаются в грязь,
    поэтому для маленьких размеров рисунок намеренно проще и контрастнее.
    """
    work = size * scale
    image = Image.new("RGBA", (work, work), (0, 0, 0, 0))
    mask = Image.new("L", (work, work), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, work - 1, work - 1], fill=255)
    image.paste(_gradient(work).convert("RGBA"), (0, 0), mask)

    draw = ImageDraw.Draw(image)
    if size <= 20:
        # На 16–20 px кадр превращается в тонкую полоску — оставляем только
        # крупный белый треугольник, самый узнаваемый силуэт.
        play_h = int(work * 0.54)
        play_w = int(play_h * 0.86)
        cx, cy = work // 2, work // 2
        draw.polygon([(cx - play_w // 2, cy - play_h // 2),
                      (cx - play_w // 2, cy + play_h // 2),
                      (cx + play_w // 2, cy)], fill=(255, 255, 255, 255))
        return image.resize((size, size), Image.LANCZOS)

    frame_w = int(work * 0.70)
    frame_h = int(work * 0.52)
    x0 = (work - frame_w) // 2
    y0 = (work - frame_h) // 2
    radius = max(2, int(work * 0.085))
    draw.rounded_rectangle([x0, y0, x0 + frame_w, y0 + frame_h],
                           radius=radius, fill=(255, 255, 255, 255))

    play_h = int(frame_h * 0.62)
    play_w = int(play_h * 0.84)
    cx, cy = work // 2, work // 2
    draw.polygon([(cx - play_w // 2, cy - play_h // 2),
                  (cx - play_w // 2, cy + play_h // 2),
                  (cx + play_w // 2, cy)], fill=BLUE_TOP + (255,))
    return image.resize((size, size), Image.LANCZOS)


def render_vector(size: int) -> Image.Image:
    """Полный логотип из SVG (со звёздочками) для 40 px и больше."""
    if HAS_CAIRO:
        png = cairosvg.svg2png(url=str(SVG), output_width=size, output_height=size)
        return Image.open(io.BytesIO(png)).convert("RGBA")
    # Резерв, если cairosvg недоступен: увеличенный упрощённый рисунок.
    image = render_bold(max(size, 32), scale=4)
    return image.resize((size, size), Image.LANCZOS)


def render(size: int) -> Image.Image:
    return render_bold(size) if size <= 32 else render_vector(size)


def _dib(image: Image.Image) -> bytes:
    """Классический BMP-кадр иконки (BGRA, снизу вверх) + AND-маска.

    PNG-кадры Windows понимает для 256x256, но для мелких размеров надёжнее
    стандартный DIB: его читают и проводник, и Delphi-установщик, и старые
    инструменты, которыми проверяют .ico.
    """
    width, height = image.size
    rgba = image.convert("RGBA")
    pixels = bytearray()
    for y in range(height - 1, -1, -1):
        row = rgba.crop((0, y, width, y + 1)).tobytes()
        for x in range(width):
            r, g, b, a = row[x * 4:x * 4 + 4]
            pixels += bytes((b, g, r, a))
    mask_row = ((width + 31) // 32) * 4
    mask = bytes(mask_row * height)
    header = struct.pack("<IiiHHIIiiII", 40, width, height * 2, 1, 32, 0,
                         len(pixels) + len(mask), 0, 0, 0, 0)
    return header + bytes(pixels) + mask


def write_ico(path: Path, images: dict[int, Image.Image]) -> None:
    """Собрать .ico: DIB-кадры для 16–128, PNG для 256 (как делает Windows)."""
    payloads: list[bytes] = []
    for size in sorted(images):
        if size >= 256:
            buffer = io.BytesIO()
            images[size].save(buffer, format="PNG", optimize=True)
            payloads.append(buffer.getvalue())
        else:
            payloads.append(_dib(images[size]))

    entries: list[bytes] = []
    offset = 6 + 16 * len(payloads)
    for size, payload in zip(sorted(images), payloads):
        dimension = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", dimension, dimension,
                                   0, 0, 1, 32, len(payload), offset))
        offset += len(payload)
    header = struct.pack("<HHH", 0, 1, len(payloads))
    path.write_bytes(header + b"".join(entries) + b"".join(payloads))


def main() -> int:
    OUT.mkdir(exist_ok=True)
    print(f"Генерация иконок из {SVG.name}…")
    images: dict[int, Image.Image] = {}
    for size in SIZES:
        image = render(size)
        image.save(OUT / f"icon_{size}.png", "PNG")
        images[size] = image
        print(f"  {size}x{size} OK")

    ico_path = OUT / "icon.ico"
    write_ico(ico_path, images)
    print(f"{ico_path.name}: {len(images)} размеров, "
          f"{ico_path.stat().st_size // 1024} КБ")

    logo = render_vector(256)
    logo.save(OUT / "logo.png", "PNG")
    print("logo.png OK (256x256)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
