import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FF = Path(r"C:\Users\bosya\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe")
old_v = next(Path("out_user").glob("*.mp4"))
new_v = next(Path("out_t3").glob("*.mp4"))
subprocess.run([str(FF), "-hide_banner", "-loglevel", "error", "-y", "-ss", "12.7",
                "-i", str(old_v), "-frames:v", "1", "cmp_old.png"], check=True)
subprocess.run([str(FF), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.2",
                "-i", str(new_v), "-frames:v", "1", "cmp_new.png"], check=True)

o = Image.open("cmp_old.png").convert("RGB")
n = Image.open("cmp_new.png").convert("RGB")
src = Image.open("user_frame.png").convert("RGB")  # оригинал 800x480 того же момента

F = ImageFont.truetype("arial.ttf", 20)
box = (620, 120, 900, 400)   # зона лица/торса на 1440x864
zo = o.crop(box).resize((560, 560), Image.LANCZOS)
zn = n.crop(box).resize((560, 560), Image.LANCZOS)
k = src.width / o.width
zs = src.crop((int(box[0]*k), int(box[1]*k), int(box[2]*k), int(box[3]*k))).resize((560, 560), Image.NEAREST)

W = 560 * 3 + 40
canvas = Image.new("RGB", (W, 600), (20, 20, 20))
canvas.paste(zs, (0, 40)); canvas.paste(zo, (280 + 20, 40)); canvas.paste(zn, (560 * 2 + 40, 40))
d = ImageDraw.Draw(canvas)
d.text((8, 10), "ОРИГИНАЛ (зум)", font=F, fill=(200, 200, 200))
d.text((308, 10), "СТАРАЯ СХЕМА (макс. шумодав+x4plus+лица без фильтра)", font=F, fill=(255, 120, 120))
d.text((608 + 8, 10), "НОВАЯ (UltraSharp+слабый шумодав+фильтр лиц)", font=F, fill=(102, 255, 178))
canvas.save("compare_old_new.png", quality=93)

# и целиком бок о бок
full = Image.new("RGB", (o.width + n.width + 20, o.height + 30), (20, 20, 20))
full.paste(o, (0, 30)); full.paste(n, (o.width + 20, 30))
d2 = ImageDraw.Draw(full)
d2.text((8, 6), "СТАРАЯ", font=F, fill=(255, 120, 120))
d2.text((o.width + 28, 6), "НОВАЯ", font=F, fill=(102, 255, 178))
full.save("compare_old_new_full.png", quality=92)
print("saved compare_old_new.png / compare_old_new_full.png")
