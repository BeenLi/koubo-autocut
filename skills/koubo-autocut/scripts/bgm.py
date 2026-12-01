# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""第 4 步（可选）合成一段原创的轻柔垫乐 → bgm.wav

用法: uv run --script bgm.py --work <目录> [--seconds N] [--bpm 66] [--seed 7]

没有合适的免版权音乐时用它：暖色铺底 + 稀疏的毡钢琴音，和弦 Cmaj7–Am7–Fmaj7–G6 循环。
每个音符都是这里算出来的，没有采样，所以不存在版权问题。换 --seed 得到不同的旋律走向。
用户自己有曲子时跳过这一步，直接把曲子交给 mix.py。
"""
import argparse

import numpy as np

from common import load, write_wav

SR = 44100
CHORDS = [[48, 55, 59, 64, 67], [45, 52, 55, 60, 64], [41, 48, 52, 57, 60], [43, 50, 55, 59, 64]]


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def note(m, length, vel):
    t = np.arange(int(length * SR)) / SR
    s = sum(np.sin(2 * np.pi * hz(m) * h * t) * a * np.exp(-t * (1.2 + 0.9 * h)) for h, a in ((1, 1), (2, .28), (3, .08)))
    return s * np.minimum(1, t / 0.012) * vel


def pad(ms, length):
    t = np.arange(int(length * SR)) / SR
    env = np.minimum(1, t / 2.2) * np.minimum(1, (length - t) / 2.2)
    return sum(np.sin(2 * np.pi * hz(m) * d * t + p) for m in ms for d, p in ((1, 0), (1.003, 1), (0.997, 2))) * env / (3 * len(ms))


def synth(seconds, bpm=66, seed=7):
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = 4 * beat
    n = int((seconds + 6) * SR)
    ch = [np.zeros(n), np.zeros(n)]

    def put(c, t, sig, g):
        i = max(0, int(t * SR))
        m = min(len(sig), n - i)
        if m > 0:
            ch[c][i:i + m] += sig[:m] * g

    for b in range(int((seconds + 6) / bar) + 1):
        chord, t0 = CHORDS[b % 4], b * bar
        p = pad(chord[:4], bar + 2.0)
        put(0, t0, p, .16)
        put(1, t0 + 0.011, p, .16)
        bass = note(chord[0] - 12, bar, .5)
        put(0, t0, bass, .22)
        put(1, t0, bass, .22)
        for step in range(8):
            if step in (0, 3, 6) or rng.random() < 0.25:
                m = chord[rng.integers(1, 5)] + (12 if rng.random() < 0.6 else 0)
                tt = t0 + step * beat / 2 + rng.normal(0, .012)
                pan = rng.uniform(.3, .7)
                s = note(m, 3.5, rng.uniform(.45, .8))
                put(0, tt, s, .30 * (1 - pan))
                put(1, tt, s, .30 * pan)
    ir = rng.normal(0, 1, int(2.4 * SR)) * np.exp(-np.arange(int(2.4 * SR)) / (0.55 * SR))   # 简易混响
    ir = np.convolve(ir, np.ones(40) / 40, "same")

    def verb(x):
        m = 1 << int(np.ceil(np.log2(len(x) + len(ir))))
        w = np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir, m), m)[:len(x)]
        return x * .75 + w / (np.abs(w).max() + 1e-9) * np.abs(x).max() * .55

    st = np.stack([verb(ch[0]), verb(ch[1])], 1)[:int(seconds * SR)]
    st = np.stack([np.convolve(st[:, c], np.ones(24) / 24, "same") for c in (0, 1)], 1)       # 压掉高频，更柔
    return st / np.abs(st).max() * .7


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", required=True)
    ap.add_argument("--seconds", type=float, help="默认取 plan.json 的成片时长")
    ap.add_argument("--bpm", type=float, default=66)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    seconds = a.seconds or load(f"{a.work}/plan.json")["out_seconds"]
    write_wav(f"{a.work}/bgm.wav", synth(seconds, a.bpm, a.seed), SR)
    print(f"{seconds:.1f}s → {a.work}/bgm.wav")


if __name__ == "__main__":
    main()
