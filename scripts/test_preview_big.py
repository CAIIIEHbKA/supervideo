import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
from engine.preview import generate_preview
from engine.recommend import suggest
from engine.probe import probe

v = probe("face_big_v.mp4")
st = suggest(v)["presets"]["Сбалансированный"]
st.faces = False
try:
    r = generate_preview("face_big_v.mp4", st, t=0.4, report=print)
    print("PREVIEW OK", r["out_w"], r["out_h"], round(r["secs"], 1), "s")
except Exception as e:  # noqa: BLE001
    print("ERROR:", e)
