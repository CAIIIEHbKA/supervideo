import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw, ImageFont

FONT = ImageFont.truetype("arial.ttf", 22)
a = Image.open("f_orig2.png").convert("RGB")   # 480x360 источник
b = Image.open("f_enh2.png").convert("RGB")    # 960x720 результат
box_a = (150, 60, 330, 240)                     # область лица на источнике (180x180)
box_b = (300, 120, 660, 480)                    # та же область в x2 кадре (360x360)
ca = a.crop(box_a).resize((360, 360), Image.NEAREST)
cb = b.crop(box_b)
canvas = Image.new("RGB", (760, 400), (20, 20, 20))
canvas.paste(ca, (0, 40)); canvas.paste(cb, (400, 40))
d = ImageDraw.Draw(canvas)
d.text((10, 10), "БЫЛО (увеличено точками)", font=FONT, fill=(255, 209, 102))
d.text((410, 10), "СТАЛО (после прогонки)", font=FONT, fill=(102, 255, 178))
canvas.save("compare_zoom.jpg", quality=93)
print("saved")
