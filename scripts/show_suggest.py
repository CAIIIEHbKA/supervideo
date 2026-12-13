import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
from engine.probe import probe
from engine.recommend import suggest, PRESET_BALANCED

v = probe(sys.argv[1] if len(sys.argv) > 1 else "test3.mp4")
r = suggest(v)
print("targets:", r["targets"], "recommended:", r["recommended"])
for name, st in r["presets"].items():
    print(f"{name}: target={st.target_long} q={st.quality} denoise={st.denoise} "
          f"deblock={st.deblock} rife={st.rife} faces={st.faces}")
