import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
import subprocess
ROOT = Path(__file__).resolve().parents[1]
RS = ROOT / "tools" / "realesrgan" / "realesrgan-ncnn-vulkan.exe"
MODELS = ROOT / "tools" / "realesrgan" / "models"
FRAME = ROOT / "user_frame.png"

# A: апскейл ×3 без лиц
subprocess.run([str(RS), "-i", str(FRAME), "-o", str(ROOT/"var_up.png"),
                "-n", "realesrgan-x4plus", "-m", str(MODELS), "-s", "3",
                "-t", "256", "-f", "png"], capture_output=True)
print("var_up done")

# B: сначала GFPGAN на весь кадр (как делает этап лиц), потом то же
from engine.faces import get_restorer, _imread_u, _imwrite_u
r = get_restorer()
img = _imread_u(str(FRAME))
_, faces, restored = r.enhance(img, has_aligned=False, only_center_face=False,
                               paste_back=True)
print("GFPGAN found faces:", 0 if faces is None else len(faces))
_imwrite_u(str(ROOT/"var_face.png"), restored)
subprocess.run([str(RS), "-i", str(ROOT/"var_face.png"), "-o", str(ROOT/"var_face_up.png"),
                "-n", "realesrgan-x4plus", "-m", str(MODELS), "-s", "3",
                "-t", "256", "-f", "png"], capture_output=True)
print("var_face_up done")

from PIL import Image
a = Image.open(ROOT/"var_up.png").convert("RGB")
b = Image.open(ROOT/"var_face_up.png").convert("RGB")
w = a.width + b.width + 10
canvas = Image.new("RGB", (w, max(a.height, b.height)+30), (20, 20, 20))
canvas.paste(a, (0, 30)); canvas.paste(b, (a.width+10, 30))
from PIL import ImageDraw, ImageFont
F = ImageFont.truetype("arial.ttf", 22)
d = ImageDraw.Draw(canvas)
d.text((8, 4), "без GFPGAN", font=F, fill=(255, 209, 102))
d.text((a.width+18, 4), "с GFPGAN", font=F, fill=(255, 120, 120))
canvas.save(ROOT/"var_compare.png", quality=92)
print("saved var_compare.png")
