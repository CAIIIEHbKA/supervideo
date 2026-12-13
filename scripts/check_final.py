import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw, ImageFont

orig = Image.open("user_frame.png").convert("RGB")          # кадр-оригинал 800x480
fin = Image.open("final_check.png").convert("RGB")          # кадр из готового файла 1440x864
print("sizes:", orig.size, fin.size)

k = fin.width / orig.width
box = (30, 40, 190, 200)                                    # та же тёмная зона стены
co = orig.crop(box).resize((640, 640), Image.NEAREST)
cf = fin.crop((int(box[0] * k), int(box[1] * k),
               int(box[2] * k), int(box[3] * k))).resize((640, 640), Image.LANCZOS)
F = ImageFont.truetype("arial.ttf", 22)
canvas = Image.new("RGB", (1290, 680), (20, 20, 20))
canvas.paste(co, (0, 40)); canvas.paste(cf, (650, 40))
d = ImageDraw.Draw(canvas)
d.text((8, 8), "ОРИГИНАЛ (то же место), зум x4", font=F, fill=(255, 209, 102))
d.text((658, 8), "ИТОГОВЫЙ ФАЙЛ после полной обработки, зум x2", font=F, fill=(102, 255, 178))
canvas.save("check_final_video.png")

# и весь кадр целиком, чтобы проверить сетку по всей площади
th = Image.new("RGB", (1440, 880), (20, 20, 20))
th.paste(fin, (0, 24))
ImageDraw.Draw(th).text((8, 4), "КАДР ИЗ ГОТОВОГО ФАЙЛА целиком (проверка на сетку по всей площади)",
                        font=F, fill=(150, 200, 255))
th.save("check_final_full.png")
print("saved")
