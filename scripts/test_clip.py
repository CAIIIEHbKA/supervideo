# -*- coding: utf-8 -*-
"""Проверка пробного видео («сначала 20 секунд посмотреть качество, потом всё видео»).

Источник — синтетика из трёх РАЗНЫХ кусков по 10 секунд: у каждого своя картинка
(testsrc / testsrc2 / полосы) и свой тон звука (440 / 880 / 1320 Гц). Так видно
однозначно: пробник взят ровно из заказанного места и картинкой, и звуком.

Проверяем:
  1) длительность/число кадров/разрешение пробника = заказанное окно;
  2) картинка и звук пробника — именно этот отрезок видео;
  3) старый пробник удаляется, когда делается новый (purge_clips);
  4) обычный полный прогон не сломан и пробники не лезут в папку результата.

Запуск:  .venv\\Scripts\\python.exe scripts\\test_clip.py
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from engine.paths import get_tools                                        # noqa: E402
from engine.pipeline import (CLIP_DIR, purge_clips, run_clip,             # noqa: E402
                             run_job)
from engine.probe import probe                                            # noqa: E402
from engine.settings import JobSettings                                   # noqa: E402

TMP = ROOT / "work" / "_clip_check"
W, H, FPS = 640, 360, 25
SEG = 10.0                                     # длина одного куска источника
SHOTS = ("testsrc", "testsrc2", "smptebars")
TONES = (440.0, 880.0, 1320.0)                 # тон i-го куска, Гц


def ff(*args: str) -> None:
    t = get_tools()
    r = subprocess.run([str(t.ffmpeg), "-hide_banner", "-loglevel", "error", "-y"]
                       + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg не смог: {(r.stderr or '').strip()[:300]}")


def make_source() -> Path:
    """30 с: 0-10 testsrc/440 Гц, 10-20 testsrc2/880 Гц, 20-30 полосы/1320 Гц."""
    TMP.mkdir(parents=True, exist_ok=True)
    outs = []
    for i, (shot, hz) in enumerate(zip(SHOTS, TONES)):
        out = TMP / f"p{i + 1}.mp4"
        ff("-f", "lavfi", "-i",
           f"{shot}=size={W}x{H}:rate={FPS}:duration={SEG:g}",
           "-f", "lavfi", "-i",
           f"sine=frequency={hz:g}:sample_rate=44100:duration={SEG:g}",
           "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", str(out))
        outs.append(out)
    lst = TMP / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in outs), encoding="utf-8")
    src = TMP / "src30.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(src))
    return src


def gray(path: str, t: float) -> list[int]:
    """Яркостный профиль кадра 32×18 — дешёвый «отпечаток» картинки."""
    tl = get_tools()
    r = subprocess.run([str(tl.ffmpeg), "-hide_banner", "-loglevel", "error",
                        "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1",
                        "-vf", "scale=32:18", "-f", "rawvideo", "-pix_fmt",
                        "gray", "-"], capture_output=True)
    return list(r.stdout)


def pcm(path: str, t: float, secs: float = 1.0) -> list[int]:
    """Звук отрезка как PCM 8 кГц моно."""
    tl = get_tools()
    r = subprocess.run([str(tl.ffmpeg), "-hide_banner", "-loglevel", "error",
                        "-ss", f"{t:.3f}", "-i", path, "-t", f"{secs:.3f}",
                        "-vn", "-f", "s16le", "-ac", "1", "-ar", "8000", "-"],
                       capture_output=True)
    b = r.stdout
    return list(memoryview(b).cast("h")) if b else []


def tone_energy(samples: list[int], freq: float, fs: int = 8000) -> float:
    """Goertzel: энергия частоты freq в отрезке.

    Сравнивать сэмплы звука «пиксель в пиксель» нельзя: тот же тон при сдвиге
    на долю периода даёт огромную разницу. А вот «КАКОЙ тон звучит» — проверка
    надёжная: у каждого куска источника своя частота.
    """
    if not samples:
        return 0.0
    k = round(freq * len(samples) / fs)
    w = 2 * math.pi * k / len(samples)
    coeff, s1, s2 = 2 * math.cos(w), 0.0, 0.0
    for x in samples:
        s0 = x + coeff * s1 - s2
        s2, s1 = s1, s0
    return math.sqrt(max(0.0, s1 * s1 + s2 * s2 - coeff * s1 * s2)) / len(samples)


def dominant_tone(path: str, t: float, secs: float = 1.0) -> float:
    s = pcm(path, t, secs)
    best = max(TONES, key=lambda f: tone_energy(s, f))
    return best


def mean_abs(a: list[int], b: list[int]) -> float:
    n = min(len(a), len(b))
    if n < 32:
        return 1e9
    return sum(abs(x - y) for x, y in zip(a[:n], b[:n])) / n


def ffprobe_info(path: Path) -> tuple[float, int, int, int, bool]:
    t = get_tools()
    r = subprocess.run([str(t.ffprobe), "-v", "error", "-print_format", "json",
                        "-show_format", "-show_streams", str(path)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    has_audio = any(s.get("codec_type") == "audio" for s in d.get("streams", []))
    return (float(d.get("format", {}).get("duration") or 0),
            int(v.get("width") or 0), int(v.get("height") or 0),
            int(v.get("nb_frames") or 0), has_audio)


def cheap_settings() -> JobSettings:
    """Дёшево и быстро: важна не красота картинки, а правильность отрезка."""
    return JobSettings(target_long=1280, denoise=0, deblock=False, rife=False,
                       faces=False, quality="fast")


def main() -> int:
    fails: list[str] = []

    def check(name: str, ok: bool, extra: str = "") -> None:
        print(("  ✓ " if ok else "  ✗ ") + name + (f"  [{extra}]" if extra else ""))
        if not ok:
            fails.append(name)

    src = make_source()
    v = probe(str(src))
    print(f"источник: {src.name} {v.display_w}×{v.display_h} {v.duration:.1f} с "
          f"{v.frames_est} кадров, аудио={v.acodec}")

    START, SECS = 12.0, 8.0
    print(f"\n=== пробник: {SECS:g} с с {START:g} с (кусок 2: 880 Гц) ===")
    out = run_clip(str(src), cheap_settings(), START, SECS,
                   on_progress=lambda s, f, m: None)
    dur, w, h, nf, has_a = ffprobe_info(out)
    print(f"пробник: {out.name}")
    check("файл лежит в папке пробников, а не в результате",
          out.parent == CLIP_DIR, str(out.parent))
    check("имя помечено как пробник", out.name.startswith("ПРОБНИК"), out.name)
    check(f"длительность ≈ {SECS:g} с", abs(dur - SECS) <= 0.2, f"{dur:.3f} с")
    check(f"кадров = {int(SECS * FPS)}", abs(nf - SECS * FPS) <= 3, str(nf))
    check("разрешение 1280×720", (w, h) == (1280, 720), f"{w}×{h}")
    check("звук в пробнике есть", has_a)

    # картинка: своя позиция против чужих
    mine_v = gray(str(out), 0.5)
    ok_v = mean_abs(mine_v, gray(str(src), START + 0.5))
    bad_v = min(mean_abs(mine_v, gray(str(src), t)) for t in (2.5, 5.0, 22.5, 27.0))
    check("картинка = нужное место видео", ok_v < bad_v,
          f"своё {ok_v:.1f} vs чужое {bad_v:.1f}")

    # звук: и в начале, и в конце пробника должен звучать тон второго куска
    t_first = dominant_tone(str(out), 0.5)
    t_last = dominant_tone(str(out), SECS - 1.0)
    check("звук в начале пробника = звук нужного места", t_first == 880.0,
          f"{t_first:g} Гц (ждался 880)")
    check("звук в конце пробника = звук нужного места", t_last == 880.0,
          f"{t_last:g} Гц (ждался 880)")

    # контроль самого теста: другие места источника дают другие тоны
    check("тест различает куски источника",
          dominant_tone(str(src), 2.0) == 440.0
          and dominant_tone(str(src), 25.0) == 1320.0,
          f"0-10 с: {dominant_tone(str(src), 2.0):g} Гц, "
          f"25 с: {dominant_tone(str(src), 25.0):g} Гц")

    # старый пробник не копится
    before = len(list(CLIP_DIR.glob("ПРОБНИК*")))
    out2 = run_clip(str(src), cheap_settings(), 2.0, 4.0)
    after = len(list(CLIP_DIR.glob("ПРОБНИК*")))
    check("старый пробник удаляется при новом", after == 1 and before >= 1,
          f"было {before}, стало {after}")
    check("звук нового пробника взят из другого места",
          dominant_tone(str(out2), 1.0) == 440.0,
          f"{dominant_tone(str(out2), 1.0):g} Гц")

    # обычный полный прогон не сломан
    print("\n=== обычный полный прогон (мелкий, для проверки) ===")
    full_dir = TMP / "full"
    st2 = cheap_settings()
    st2.target_long = 640
    st2.output_dir = str(full_dir)
    full = run_job(str(src), st2, on_progress=lambda s, f, m: None)
    fdur, fw, fh, fnf, _ = ffprobe_info(full)
    check("полный прогон: длительность = всё видео", abs(fdur - v.duration) <= 0.3,
          f"{fdur:.2f} с vs {v.duration:.2f} с")
    check("полный прогон: кадров столько же", abs(fnf - v.frames_est) <= 5,
          f"{fnf} vs {v.frames_est}")
    check("пробники не попали в папку результата",
          not any(p.name.startswith("ПРОБНИК") for p in full_dir.glob("*")))

    purged = purge_clips()
    check("purge_clips чистит папку пробников",
          purged >= 1 and not any(p.name.startswith("ПРОБНИК")
                                  for p in CLIP_DIR.glob("*")), f"удалено {purged}")

    print("\n" + ("ВСЁ СОШЛО" if not fails else "ПРОВАЛЫ: " + ", ".join(fails)))
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
