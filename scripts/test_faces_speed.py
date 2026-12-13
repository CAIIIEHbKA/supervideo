import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
from engine.faces import get_restorer, _imread_u

r = get_restorer()
img = _imread_u("tools/lena.jpg")
for i in range(4):
    t0 = time.time()
    _, face, _ = r.enhance(img, has_aligned=False, only_center_face=False,
                           paste_back=True)
    print(f"iter {i}: {time.time()-t0:.2f}s face={face is not None}")
