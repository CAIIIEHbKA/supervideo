# -*- coding: utf-8 -*-
"""Генерация фанфар (WAV, 16-bit stereo) без внешних файлов-семплов.

Сигнальная мелодия: восходящий фанфарный мотив (C5 E5 G5 C6) и финальный
мажорный аккорд с вибрато и «колокольчиками» — синтез аддитивный,
«медные» гармоники с шумовой атакой.
"""
import math
import struct
import sys
import wave

SR = 44100
N = lambda hz: hz / SR


def brass(freq, dur, vib=0.0, t0offset=0.0):
    """Медный тональный слой: гармоники + шумовой «язык» + огибающая."""
    n = int(SR * dur)
    out = [0.0] * n
    amps = [1.0, 0.62, 0.38, 0.22, 0.12, 0.06, 0.03]
    ph0 = 0.4
    att = int(SR * 0.012)
    for i in range(n):
        t = i / SR
        f = freq * (1.0 + vib * math.sin(2 * math.pi * 5.3 * t)
                   * (0 if t < 0.15 else 1.0))
        s = 0.0
        for k, a in enumerate(amps, start=1):
            s += a * math.sin(2 * math.pi * f * k * t + ph0 * k)
        # шумовая атака (язык духового)
        if i < SR * 0.02:
            s += 0.10 * (((i * 1103515245 + 12345) >> 16) % 1000 / 500.0 - 1.0)
        env = (i / att) if i < att else math.exp(-(i - att) / (SR * dur * 0.45))
        out[i] = s * env * 0.34
    return out


def bell(freq, dur):
    n = int(SR * dur)
    out = [0.0] * n
    parts = [(1.0, 1.0), (2.76, 0.30), (5.40, 0.12)]
    for i in range(n):
        t = i / SR
        s = sum(a * math.sin(2 * math.pi * freq * f * t) for f, a in parts)
        env = math.exp(-i / (SR * dur * 0.35))
        out[i] = s * env * 0.16
    return out


def mix(dst, src, at):
    for i, v in enumerate(src):
        j = at + i
        if j < len(dst):
            dst[j] += v


def main(outpath):
    total = int(SR * 3.0)
    L = [0.0] * total

    C5, E5, G5, C6 = 523.25, 659.25, 783.99, 1046.5
    motif = [(C5, 0.13), (E5, 0.13), (G5, 0.13), (C6, 0.42)]
    pos = int(SR * 0.05)
    for f, d in motif:
        mix(L, brass(f, d), pos)
        pos += int(SR * d * 0.96)

    # финальный аккорд C-dur с расстановкой (c-luster)
    chord_at = pos + int(SR * 0.05)
    for f, det, vib in ((C5, 0.9985, 0.0030), (E5, 1.0015, 0.0032),
                        (G5, 0.9990, 0.0028), (C6, 1.0012, 0.0030),
                        (C5, 1.0, 0.0025), (G5, 1.0018, 0.0035)):
        mix(L, brass(f, 1.7, vib=vib), chord_at)
    mix(L, bell(C6 * 2, 1.8), chord_at + int(SR * 0.02))
    mix(L, bell(E5 * 4, 1.4), chord_at + int(SR * 0.05))

    # плавный сброс хвоста
    fade = int(SR * 0.45)
    start = total - fade
    amp = max(abs(min(L)), abs(max(L)), 1e-9)
    scale = 0.92 / amp
    for i in range(total):
        g = 1.0 if i < start else (total - i) / fade
        L[i] *= scale * g

    # стерео-расширение: правый канал на 0.8 мс позже и чуть тише
    dly = int(SR * 0.0008)
    R = [0.0] * dly + L[:-dly]
    R = [v * 0.92 for v in R]

    with wave.open(outpath, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = bytearray()
        for i in range(total):
            a = int(max(-1.0, min(1.0, L[i])) * 32767)
            b = int(max(-1.0, min(1.0, R[i])) * 32767)
            frames += struct.pack("<hh", a, b)
        w.writeframes(bytes(frames))
    print("OK", outpath, total / SR, "s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "fanfare.wav")
