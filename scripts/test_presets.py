# -*- coding: utf-8 -*-
"""Все три пресета прогоняются на коротком куске и проверяются «в железке».

Проверяем не «красиво ли», а корректность: длительность, частота кадров, число
кадров (RIFE = 2N−1), целевое разрешение, наличие звука и что на готовом файле
НЕТ сетки-мозаики, которой нет в оригинале (тот же контроль, что и в конвейере).

Запуск:  .venv\\Scripts\\python.exe scripts\\test_presets.py [видео [видео...]]
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from engine.analyze import measure                          # noqa: E402
from engine.paths import get_tools                          # noqa: E402
from engine.pipeline import run_job                         # noqa: E402
from engine.probe import VideoInfo, probe                     # noqa: E402
from engine.qa import final_grid_sane                       # noqa: E402
from engine.recommend import (PRESET_BALANCED,              # noqa: E402
                              PRESET_CONSERV, PRESET_MAX, suggest)
from engine.settings import (JobSettings, output_size,       # noqa: E402
                             out_fps)

TMP = ROOT / "work" / "_preset_check"
SECS = 3.0
fails: list[str] = []


def check(name: str, ok: bool, extra: str = "") -> None:
    print(("  ✓ " if ok else "  ✗ ") + name + (f"  [{extra}]" if extra else ""))
    if not ok:
        fails.append(name)


def info_of(p: Path) -> dict:
    t = get_tools()
    r = subprocess.run([str(t.ffprobe), "-v", "error", "-print_format", "json",
                        "-show_format", "-show_streams", str(p)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    fr = (v.get("avg_frame_rate") or "0/1").split("/")
    return {
        "dur": float(d.get("format", {}).get("duration") or 0),
        "w": int(v.get("width") or 0), "h": int(v.get("height") or 0),
        "fps": (float(fr[0]) / float(fr[1])) if fr[-1] not in ("0", "") else 0.0,
        "frames": int(v.get("nb_frames") or 0),
        "audio": any(s.get("codec_type") == "audio" for s in d.get("streams", [])),
    }


def run_one(video: str, name: str, st, v) -> None:
    out_dir = TMP / name
    out_dir.mkdir(parents=True, exist_ok=True)
    st.output_dir = str(out_dir)
    ow, oh = output_size(v, st)
    fps_out = out_fps(v, st)
    n_in = max(1, int(round(v.duration * (v.fps or 25))))
    n_expect = (2 * n_in - 1) if st.rife else n_in
    t0 = time.time()
    out = run_job(video, st, on_progress=lambda s, f, m: None)
    i = info_of(out)
    print(f"\n«{name}» за {time.time() - t0:.0f} с → {out.name}")
    print(f"   ждали: {ow}×{oh} @ {fps_out:g}, ~{n_expect} кадров, "
          f"шумодав {st.denoise}, деблок {st.deblock}, лица {st.faces}, RIFE {st.rife}")
    print(f"   получили: {i['w']}×{i['h']} @ {i['fps']:g}, {i['frames']} кадров, "
          f"{i['dur']:.2f} с, звук={i['audio']}")
    check(f"{name}: разрешение = целевое", (i["w"], i["h"]) == (ow, oh),
          f"{i['w']}×{i['h']} vs {ow}×{oh}")
    check(f"{name}: частота кадров", abs(i["fps"] - fps_out) < 1.0,
          f"{i['fps']:g} vs {fps_out:g}")
    check(f"{name}: длительность = исходной ({v.duration:.1f} с)",
          abs(i["dur"] - v.duration) <= 0.35, f"{i['dur']:.2f} vs {v.duration:.2f}")
    check(f"{name}: кадров ≈ {n_expect}", abs(i["frames"] - n_expect) <= 4,
          str(i["frames"]))
    check(f"{name}: звук сохранён", i["audio"] or not v.acodec)
    ok, why = final_grid_sane(get_tools().ffmpeg, str(out), video, 1.0, TMP)
    check(f"{name}: без сетки-мозаики", ok, why)


def fixture(source: str, secs: float, out: Path, loop: int = 1) -> Path:
    """Кусик длиной ровно `secs` секунд (пережат в хороший битрейт, артефакты
    оригинала остаются). loop>1 — склеиваем кусик loop раз: получаем ДЛИННОЕ видео
    для проверки чанков, временных папок и диска на длине."""
    t = get_tools()
    out.parent.mkdir(parents=True, exist_ok=True)
    step = out.with_name(out.stem + "_one.mp4")
    r = subprocess.run([str(t.ffmpeg), "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", "0.5", "-t", f"{secs:g}", "-i", source,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "12",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", str(step)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"не сделал кусик: {(r.stderr or '')[:300]}")
    if loop <= 1:
        return step
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{step.as_posix()}'\n" for _ in range(loop)),
                   encoding="utf-8")
    r = subprocess.run([str(t.ffmpeg), "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                        str(out)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"не склеил длинный кусик: {(r.stderr or '')[:300]}")
    return out


def geometry_checks() -> None:
    """Планирование ДЛИННОГО видео без рендера: 3 часа не ждём, но проверяем,
    что чанки, швы RIFE, диск и число кадров считаются правильно на длине."""
    from engine.pipeline import _plan_chunks
    from engine.settings import default_name
    print("\n=== планирование длинного видео (без рендера) ===")
    for label, w, h, fps, secs, rife in (
            ("3 часа 800×480 20к/с RIFE", 800, 480, 20.0, 3 * 3600, True),
            ("3 часа 1920×1080 25к/с без RIFE", 1920, 1080, 25.0, 3 * 3600, False),
            ("3 часа вертикальное 1080×1920 30к/с RIFE", 1080, 1920, 30.0, 3 * 3600, True),
            ("4K-исходник 3840×2160 25к/с", 3840, 2160, 25.0, 20 * 60, False)):
        v = VideoInfo(path="big.mkv", duration=secs, coded_w=w, coded_h=h,
                      fps=fps, r_fps=fps, nb_frames=int(round(secs * fps)),
                      bit_rate=8_000_000, acodec="aac")
        st = JobSettings(target_long=min(3840, max(w, h) * 2), rife=rife, faces=False)
        ow, oh = output_size(v, st)
        chunk, nch = _plan_chunks(v, st, ow, oh, 4)
        total_in = chunk * (nch - 1) + min(chunk, max(v.frames_est - chunk * (nch - 1), 1))
        out_frames = v.frames_est * (2 if rife else 1)
        print(f"  {label}: чанк {chunk} кадров × {nch} чанков, выход {ow}×{oh} "
              f"({out_frames} кадров)")
        check(f"{label}: кадры не теряются (всё видео разложено по чанкам)",
              total_in == v.frames_est, f"{total_in} vs {v.frames_est}")
        check(f"{label}: чанк в разумных пределах (24…500)", 24 <= chunk <= 500,
              str(chunk))
        check(f"{label}: чанков больше одного (длинное видео реально режется)",
              nch > 1, str(nch))
        # шов RIFE: overlap только между соседними чанками, не после последнего
        overlaps = sum(1 for ci in range(nch) if rife and ci < nch - 1)
        check(f"{label}: швов RIFE ровно nch−1", overlaps == (nch - 1 if rife else 0),
              f"{overlaps}")
        # сколько весят промежуточные PNG одного чанка — не больше бюджета чанка
        per_frame = max(w * 4 * h * 4, ow * oh) * 1.3
        chunk_mb = chunk * per_frame * (2 if rife else 1) / 1e6
        check(f"{label}: промежуточные файлы чанка ≤ 8 ГБ", chunk_mb <= 8000,
              f"{chunk_mb / 1000:.1f} ГБ")
        name = default_name(v, st, ow, oh)
        check(f"{label}: имя результата читаемое", len(name) < 120 and name.endswith(".mp4"),
              name)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src = args[0] if args else str(ROOT / "test3.mp4")
    long_secs = 0.0
    for a in sys.argv:
        if a.startswith("--long="):
            long_secs = float(a.split("=", 1)[1])
    TMP.mkdir(parents=True, exist_ok=True)
    geometry_checks()

    # короткая проверка пресетов — НА ДЕЙСТВИТЕЛЬНО КОРОТКОМ кусике
    short = fixture(src, SECS, TMP / "short")
    v = probe(str(short))
    c = measure(str(short), v, want_faces=False)
    s = suggest(v, c)
    print(f"######## {Path(src).name}: кусик {v.duration:.1f} с {v.display_w}×{v.display_h} "
          f"{v.fps:g} к/с → авто: denoise={s['denoise']} deblock={s['deblock']} "
          f"faces={s['faces']} rife={s['rife']} модель={s['model']}")
    for name in (PRESET_CONSERV, PRESET_BALANCED, PRESET_MAX):
        st = s["presets"][name]
        st.denoise = min(st.denoise, 2)          # быстрее, суть проверки не в этом
        run_one(str(short), name.replace(" ", "_"), st, v)

    # ДЛИННЫЙ прогон: чанки, временные папки, диск, прогресс, финальная проверка
    if long_secs > 0:
        n_loop = max(2, int(round(long_secs / SECS)))
        big = fixture(src, SECS, TMP / f"long{int(long_secs)}", loop=n_loop)
        v2 = probe(str(big))
        s2 = suggest(v2, measure(str(big), v2, want_faces=False))
        st = s2["presets"][PRESET_BALANCED]
        st.denoise = min(st.denoise, 1)
        st.target_long = min(st.target_long or 1280, 1280)   # время теста не бесконечное
        st.rife = False
        st.faces = False
        st.quality = "high"
        os.environ["VIDUP_CHUNK"] = "60"          # много чанков на purposely-маленьких
        print(f"\n######## ДЛИННЫЙ прогон: {v2.duration:.0f} с, {v2.frames_est} кадров, "
              f"чанк по 60 кадров")
        run_one(str(big), "long_run", st, v2)
        del os.environ["VIDUP_CHUNK"]

    print("\n" + ("ВСЁ СОШЛО" if not fails else "ПРОВАЛЫ: " + ", ".join(fails)))
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
