import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
import subprocess
import cv2
import numpy as np
from engine.faces import _imread_u, get_restorer

FF = Path(r"C:\Users\bosya\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe")
r = get_restorer()

# скан кадров: где GFPGAN вообще детектит лицо и какое оно
rows = []
crops = []
for t10 in range(0, 30, 2):        # t = 0.0 .. 2.8 шагами 0.2
    t = t10 / 10.0
    fr = Path(f"t3_f{t:.1f}.png")
    subprocess.run([str(FF), "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", f"{t:.1f}", "-i", "test3.mp4", "-frames:v", "1",
                    str(fr)], check=True)
    img = _imread_u(str(fr))
    fh = r.face_helper
    fh.clean_all()
    fh.read_image(img)
    fh.get_face_landmarks_5(only_center_face=False, eye_dist_threshold=5)
    fh.align_warp_face()
    n = len(fh.cropped_faces)
    line = f"t={t:.1f} faces={n}"
    for i, crop in enumerate(fh.cropped_faces):
        lms = np.asarray(fh.all_landmarks_5[i][:5])
        span = max(lms[:, 0].max() - lms[:, 0].min(),
                   lms[:, 1].max() - lms[:, 1].min())
        side = span * 1.7
        g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(g, cv2.CV_64F).var()
        line += f" | side={side:.0f} lap={lap:.0f}"
        if len(crops) < 6:
            crops.append((t, crop))
    print(line)
    rows.append(line)

# варианты качества для первых найденных лиц
from basicsr.utils import img2tensor, tensor2img
from torchvision.transforms.functional import normalize
mont = []
labels = []
for t, crop in crops:
    for wname, w, mix in (("orig", None, None), ("w05", 0.5, 1.0), ("mix50", 0.5, 0.5)):
        if w is None:
            rst = crop
        else:
            ct = img2tensor(crop / 255., bgr2rgb=True, float32=True)
            normalize(ct, (0.5, 0.5, 0.5), (0.5, 0.5, 0.5), inplace=True)
            out = r.gfpgan(ct.unsqueeze(0).to(r.device), return_rgb=False,
                           weight=w)[0]
            rst = tensor2img(out.squeeze(0), rgb2bgr=True, min_max=(-1, 1))
            rst = cv2.addWeighted(crop, 1 - mix, rst, mix, 0)
        mont.append(rst)
        labels.append(f"t{t} {wname}")
grid = np.vstack([np.hstack(mont[i * 3:(i + 1) * 3]) for i in range(len(crops))])
cv2.imwrite("face_gate_test.png", grid)
print("saved face_gate_test.png", grid.shape, labels)
