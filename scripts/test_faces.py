import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from engine.faces import get_restorer, _imread_u, _imwrite_u

t0 = time.time()
r = get_restorer()
print(f"restorer loaded in {time.time()-t0:.1f}s")

img = _imread_u("tools/lena.jpg")
print("img:", None if img is None else img.shape)
t0 = time.time()
aligned, face, restored = r.enhance(img, has_aligned=False,
                                    only_center_face=False, paste_back=True)
print(f"enhance: {time.time()-t0:.2f}s, face_found={face is not None}")
if restored is not None:
    _imwrite_u("lena_gfpgan.png", restored)
    print("saved lena_gfpgan.png")
