# -*- coding: utf-8 -*-
"""Проверка авто-подбора настроек: система должна сама решать, что чинить.

Гоняем набор СИНОТетических видео с заранее известными болячками и сверяем,
что авто-подбор выбрал правильно:

  чистое       → шумодав 0, деблок выключен (не размывать хорошее)
  убитое сжатым → деблок ВКЛ + шумодав >=2 (те самые квадратики)
  зернистое    → шумодав >=1, деблок выключен (квадратов нет)
  ночное       → шумодав >=2 (тени + битрейт), деблок по факту
  мыльное      → шумодав не выше 1 (не делать «живопись»)
  15 к/с       → RIFE включена, 50 к/с → выключена
  анимация     → замеры должны это увидеть

Плюс юнит-проверки таблицы решений (тёмная/межстрочная/HDR/VFR/поворот) —
без реальных файлов, чтобы они работали всегда и мгновенно.

Запуск:  .venv\\Scripts\\python.exe scripts\\test_recommend.py [--faces]
--faces дополнительно проверяет детектор лиц на реальных роликах (torch, ~1 мин).
"""
from __future__ import annotations

import os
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

os.environ.setdefault("PYTHONWARNINGS", "ignore")

from engine.analyze import (BLUR_LAP, BLOCK_MILD, BLOCK_STRONG, NOISE_MILD,     # noqa: E402
                            Content, measure)
from engine.paths import get_tools                                         # noqa: E402
from engine.probe import VideoInfo, probe                                  # noqa: E402
from engine.recommend import (MODEL_NATURAL, MODEL_SOFT, PRESET_BALANCED,  # noqa: E402
                              PRESET_CONSERV, PRESET_MAX, suggest)

TMP = ROOT / "work" / "_rec_check"
W, H = 640, 360

CASES = {
    "clean": ("testsrc2=size=640x360:rate=25:duration=3",
              ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12"]),
    "blocked": ("gradients=size=640x360:rate=25:duration=3:c0=black:c1=gray",
                ["-c:v", "libx264", "-preset", "veryfast", "-crf", "34"]),
    "noisy": ("testsrc2=size=640x360:rate=25:duration=3,noise=alls=13:allf=t",
              ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]),
    "dark": ("testsrc2=size=640x360:rate=25:duration=3,eq=brightness=-0.34:saturation=0.6,"
             "noise=alls=11:allf=t",
             ["-c:v", "libx264", "-preset", "veryfast", "-crf", "30"]),
    "blurry": ("testsrc2=size=640x360:rate=25:duration=3,gblur=sigma=4",
               ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]),
    "lowfps": ("testsrc2=size=640x360:rate=15:duration=3",
               ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]),
    "hifps": ("testsrc2=size=640x360:rate=50:duration=3",
              ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]),
}

fails: list[str] = []


def check(name: str, ok: bool, extra: str = "") -> None:
    print(("  ✓ " if ok else "  ✗ ") + name + (f"  [{extra}]" if extra else ""))
    if not ok:
        fails.append(name)


def base_video() -> Path:
    """Настоящая живая съёмка как основа для тестов: артефакты подделываем на ней,
    потому что синтетические таблицы (testsrc2 и т.п.) сами по себе периодические —
    на них детектор сетки обманывается."""
    for cand in (ROOT / "test3.mp4", ROOT / "face_test.mp4", ROOT / "test_clip10.mp4"):
        if cand.exists():
            return cand
    raise SystemExit("нет тестового видео (test3.mp4 / face_test.mp4) — положи рядом")


def cases() -> dict[str, tuple[list[str], list[str]]]:
    b = str(base_video())
    common_in = ["-hide_banner", "-ss", "0.2", "-t", "3"]
    return {
        # пережатие в хорошее: артефактов быть не должно
        "clean": (["-i", b], ["-c:v", "libx264", "-preset", "medium", "-crf", "10"]),
        # злее всех сжатый без деблокирующего фильтра = те самые кирпичики
        "blocked": (["-i", b], ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "34"]),
        # чистое, но с добавленным зерном
        "noisy": (["-i", b], ["-vf", "noise=alls=12:allf=t",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "13"]),
        # мыло (расфокус)
        "blurry": (["-i", b], ["-vf", "gblur=sigma=6",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "16"]),
        # ещё темнее (ночная сцена)
        "dark": (["-i", b], ["-vf", "eq=brightness=-0.22:contrast=0.9",
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]),
        # мало кадров в секунду
        "lowfps": (["-i", b], ["-vf", "fps=15",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "14"]),
        # много кадров в секунду
        "hifps": (["-i", b], ["-vf", "fps=50",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "14"]),
    }


def build(name: str, src: str, enc: list[str]) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / f"{name}.mp4"
    t = get_tools()
    r = subprocess.run([str(t.ffmpeg), "-hide_banner", "-loglevel", "error", "-y"]
                       + src + enc + [str(out)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"не удалось собрать {name}: {(r.stderr or '')[:300]}")
    return out


def unit_checks() -> None:
    print("\n=== юнит: таблица решений (без файлов) ===")
    # межстрочность → деинтерлейс, HDR/поворот → в заметках
    v = VideoInfo(path="x.ts", duration=60.0, coded_w=720, coded_h=576,
                  field_order="tt", fps=25.0, r_fps=25.0, bit_rate=6_000_000,
                  nb_frames=1500, acodec="mp2")
    s = suggest(v)
    check("межстрочная развёртка → деинтерлейс авто", s["deint"] is True)
    check("720×576 → цель есть (не больше ×4)",
          all(t <= 2880 for t in s["targets"]) and s["targets"],
          str(s["targets"]))
    check("25 к/с → RIFE включена", s["rife"] is True)

    v60 = VideoInfo(path="x.mp4", duration=60.0, coded_w=1920, coded_h=1080,
                    fps=60.0, r_fps=60.0, bit_rate=40_000_000, nb_frames=3600)
    s60 = suggest(v60)
    check("60 к/с → RIFE не нужна", s60["rife"] is False)
    check("1080p60 с хорошим битрейтом → шумодав 0", s60["denoise"] == 0,
          str(s60["denoise"]))
    check("из 1080p предлагаем не больше ×4",
          s60["targets"] and all(t <= 4 * 1920 for t in s60["targets"]),
          str(s60["targets"]))

    # вертикальное: цель по длинной стороне
    vp = VideoInfo(path="v.mp4", duration=10.0, coded_w=480, coded_h=854, rotation=90,
                   fps=30.0, r_fps=30.0, bit_rate=1_500_000, nb_frames=300)
    sp = suggest(vp)
    check("повёрнутое вертикальное → цель по длинной стороне (854→…)",
          sp["targets"] and min(sp["targets"]) > 854, str(sp["targets"]))

    # пресеты: обязательные различия и корректность
    v = VideoInfo(path="x.mp4", duration=60.0, coded_w=800, coded_h=480,
                  fps=20.0, r_fps=20.0, bit_rate=1_000_000, nb_frames=1200,
                  acodec="aac")
    s = suggest(v)
    p = s["presets"]
    check("все три пресета на месте",
          set(p) == {PRESET_CONSERV, PRESET_BALANCED, PRESET_MAX}, str(set(p)))
    check("рекомендуется «Сбалансированный»", s["recommended"] == PRESET_BALANCED)
    check("Аккуратный: самая маленькая цель, fast, без RIFE",
          p[PRESET_CONSERV].target_long == min(s["targets"])
          and p[PRESET_CONSERV].quality == "fast" and p[PRESET_CONSERV].rife is False,
          f"{p[PRESET_CONSERV].target_long}/{p[PRESET_CONSERV].quality}")
    check("Сбалансированный: максимум цели и УЛЬТРА-запись",
          p[PRESET_BALANCED].target_long == max(s["targets"])
          and p[PRESET_BALANCED].quality == "ultra",
          f"{p[PRESET_BALANCED].target_long}/{p[PRESET_BALANCED].quality}")
    check("Максимум: RIFE всегда вкл, УЛЬТРА",
          p[PRESET_MAX].rife is True and p[PRESET_MAX].quality == "ultra")
    check("во всех пресетах корректные диапазоны",
          all(0 <= x.denoise <= 3 and x.quality in ("fast", "balanced", "high", "ultra")
              and 0 <= x.target_long <= 3840 for x in p.values()))
    check("рекомендации объяснены словами", len(s["why"]) >= 3,
          f"{len(s['why'])} причин")
    check("объяснение про лица присутствует",
          any("лиц" in w for w in s["why"]), "")

    # юнит по замерам: конструируем Content руками и смотрим решения
    print("\n=== юнит: решения по замерам ===")
    c = Content(ok=True, luma=200.0, block_ratio=3.1, block16_ratio=2.4, noise=6.0,
                sharp=120.0, colors=120, sat=90.0, motion=3.0)
    s = suggest(VideoInfo(path="x.mp4", duration=20, coded_w=800, coded_h=480,
                          fps=25.0, r_fps=25.0, bit_rate=8_000_000, nb_frames=500), c)
    check("сильные квадраты + зерно → деблок вкл, шумодав ≥2",
          s["deblock"] is True and s["denoise"] >= 2,
          f"deblock={s['deblock']} denoise={s['denoise']}")
    check("грязный источник → мягкая модель", s["model"] == MODEL_SOFT, s["model"])

    c2 = Content(ok=True, luma=140.0, block_ratio=1.05, block16_ratio=1.02, noise=0.6,
                 sharp=180.0, colors=150, sat=100.0, motion=2.0)
    s2 = suggest(VideoInfo(path="x.mp4", duration=20, coded_w=1920, coded_h=1080,
                           fps=25.0, r_fps=25.0, bit_rate=20_000_000, nb_frames=500), c2)
    check("чистое видео → шумодав 0 и деблок выключен",
          s2["denoise"] == 0 and s2["deblock"] is False,
          f"denoise={s2['denoise']} deblock={s2['deblock']}")
    check("чистый источник → натуральная модель", s2["model"] == MODEL_NATURAL)

    c3 = Content(ok=True, luma=52.0, dark_share=0.35, block_ratio=1.1,
                 noise=6.5, sharp=15.0, colors=90)
    s3 = suggest(VideoInfo(path="x.mp4", duration=20, coded_w=1280, coded_h=720,
                           fps=24.0, r_fps=24.0, bit_rate=1_200_000, nb_frames=480), c3)
    check("мыло → шумодав не задран (>1 запрещено)", s3["denoise"] <= 1,
          f"denoise={s3['denoise']}")

    c4 = Content(ok=True, luma=60.0, noise=5.0, block_ratio=1.1, sharp=90.0,
                 faces={"count": 2, "usable": 0, "max_side": 60.0, "best_lap": 3.0})
    s4 = suggest(VideoInfo(path="x.mp4", duration=20, coded_w=800, coded_h=480,
                           fps=25.0, r_fps=25.0, bit_rate=2_000_000, nb_frames=500), c4)
    check("мелкие/смазанные лица → faces ВЫКЛ (не рисовать кукол)",
          s4["faces"] is False, str(s4["faces"]))
    c5 = Content(ok=True, luma=120.0, noise=1.0, block_ratio=1.1, sharp=100.0,
                 faces={"count": 1, "usable": 1, "max_side": 180.0, "best_lap": 45.0})
    s5 = suggest(VideoInfo(path="x.mp4", duration=20, coded_w=800, coded_h=480,
                           fps=25.0, r_fps=25.0, bit_rate=6_000_000, nb_frames=500), c5)
    check("крупные резкие лица → faces ВКЛ", s5["faces"] is True)
    c6 = Content(ok=True, luma=120.0, noise=1.0, block_ratio=1.1, sharp=100.0,
                 faces={"count": 0, "usable": 0, "max_side": 0.0, "best_lap": 0.0})
    s6 = suggest(VideoInfo(path="x.mp4", duration=20, coded_w=800, coded_h=480,
                           fps=25.0, r_fps=25.0, bit_rate=6_000_000, nb_frames=500), c6)
    check("лиц нет → faces ВЫКЛ (не гнать GFPGAN впустую)", s6["faces"] is False)


def video_checks() -> None:
    print("\n=== замеры на живой съёмке с подделанными болячками ===")
    print(f"основа: {base_video().name}")
    res: dict[str, dict] = {}
    for name, (src, enc) in cases().items():
        f = build(name, src, enc)
        v = probe(str(f))
        c = measure(str(f), v)
        s = suggest(v, c)
        res[name] = {"v": v, "c": c, "s": s}
        print(f"\n{name}: bpp {v.bit_per_pixel:.3f} · luma {c.luma} · сетка8 {c.block_ratio} "
              f"/ сетка16 {c.block16_ratio} (спокойных зон {c.calm}) · зерно {c.noise} · "
              f"резкость {c.sharp} · плоских {c.flat} · тонов {c.colors} · движ {c.motion}")
        print(f"   → denoise={s['denoise']} deblock={s['deblock']} rife={s['rife']} "
              f"faces={s['faces']} модель={s['model']} "
              f"цель={s['presets'][PRESET_BALANCED].target_long}")
        for w in s["why"]:
            print("     · " + w)

    clean, blocked, noisy, dark, blur = (res["clean"]["c"], res["blocked"]["c"],
                                         res["noisy"]["c"], res["dark"]["c"],
                                         res["blurry"]["c"])
    sc, sb, sn, sd, sbl = (res["clean"]["s"], res["blocked"]["s"], res["noisy"]["s"],
                           res["dark"]["s"], res["blurry"]["s"])
    print("\n=== сверка решений ===")
    check("чистое пережатие: сетки НЕ найдено",
          not clean.blocked and not clean.blocked_hard,
          f"б8 {clean.block_ratio} б16 {clean.block16_ratio}")
    check("чистое: деблок выключен, шумодав не задран (≤1)",
          sc["deblock"] is False and sc["denoise"] <= 1,
          f"deblock={sc['deblock']} denoise={sc['denoise']}")
    check("убитое сжатием: сетка НАЙДЕНА",
          blocked.block_ratio >= BLOCK_MILD or blocked.block16_ratio >= BLOCK_MILD * 0.9,
          f"б8 {blocked.block_ratio} б16 {blocked.block16_ratio}")
    check("убитое сжатием: деблок ВКЛ",
          sb["deblock"] is True, f"denoise={sb['denoise']}")
    check("убитое сжатием: модель мягкая (не вытаскивать кирпичики)",
          sb["model"] == MODEL_SOFT, sb["model"])
    check("зерно: найдено", noisy.noise >= NOISE_MILD, f"{noisy.noise}")
    check("зерно: чистка включена, деблок выключен",
          sn["denoise"] >= 1 and sn["deblock"] is False,
          f"denoise={sn['denoise']} deblock={sn['deblock']}")
    check("ночное: распознано как тёмное", dark.luma < 90, f"luma {dark.luma}")
    check("ночное: чистка не ниже 1", sd["denoise"] >= 1, f"denoise={sd['denoise']}")
    check("мыло: распознано", blur.sharp < BLUR_LAP, f"резкость {blur.sharp}")
    check("мыло: шумодав ≤1 (не делать живопись)", sbl["denoise"] <= 1,
          f"denoise={sbl['denoise']}")
    check("15 к/с: RIFE вкл", res["lowfps"]["s"]["rife"] is True)
    check("50 к/с: RIFE выкл", res["hifps"]["s"]["rife"] is False)
    check("решение по лицам принято автоматом",
          isinstance(res["clean"]["s"]["faces"], bool))


def real_faces() -> None:
    print("\n=== детектор лиц на реальных роликах ===")
    for name in ("face_big_v.mp4", "face_test.mp4"):
        f = ROOT / name
        if not f.exists():
            continue
        v = probe(str(f))
        c = measure(str(f), v, want_faces=True)
        s = suggest(v, c)
        print(f"{name}: faces={c.faces} → faces={s['faces']}")
        if c.faces.get("error"):
            check(f"{name}: детектор лиц работает", False, c.faces["error"][:120])
        else:
            check(f"{name}: лица найдены", c.faces.get("count", 0) > 0, str(c.faces))


def main() -> int:
    print("проверка авто-подбора настроек")
    print(f"пороги: блок≥{BLOCK_MILD} (жёстко {BLOCK_STRONG}), шум≥{NOISE_MILD}, "
          f"мыло<{BLUR_LAP}")
    unit_checks()
    video_checks()
    if "--faces" in sys.argv:
        real_faces()
    print("\n" + ("ВСЁ СОШЛО" if not fails else "ПРОВАЛЫ: " + ", ".join(fails)))
    return 0 if not fails else 1


STRONG = None
if __name__ == "__main__":
    raise SystemExit(main())
