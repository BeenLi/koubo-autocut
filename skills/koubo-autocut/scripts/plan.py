# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""第 3 步 编辑清单 → 剪切点 + 字幕 + 剪好的人声

用法: uv run --script plan.py <原片> [--work <目录>] [--size 1080x1920] [--zoom 1.05] [--font "Noto Sans SC"] ...

读 W/words.json 和 W/edit.json，写 W/plan.json、W/voice.wav、W/subs.ass。
edit.json 每一项是一行字幕：{"w": [[6,8],[11,13]], "en": "...", "zh": "..."}，
w 是保留的词编号区间（含两端），没列进去的词都被剪掉。

剪切点不是直接用识别的时间戳（只有词的开头，精度约 80ms），而是到波形里找静音：
词尾 = 这个词之后第一段静音的开头，词头 = 离下一个词时间戳最近的那段静音的结尾。
这样夹在两个词中间、没被识别出来的 uh 也会一起剪掉。
"""
import argparse
import os
import sys

import numpy as np

from common import load, pcm, probe_video, save, write_wav

HOP = 0.01          # 能量曲线一格 10ms
SENTENCE_END = ".?!"


def energy_db(a16, sr=16000):
    hop = int(sr * HOP)
    x = a16[:len(a16) // hop * hop].reshape(-1, hop)
    return 20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-7)


def silence_runs(db, min_len, floor_pct=10, top_pct=95, ratio=0.35):
    """安静的片段 [(开始秒, 结束秒)]。阈值 = 底噪 + ratio ×（语音 − 底噪），随录音环境自适应。"""
    floor, top = np.percentile(db, floor_pct), np.percentile(db, top_pct)
    quiet = db < floor + ratio * (top - floor)
    runs, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if (j - i) * HOP >= min_len - 1e-9:
                runs.append((round(i * HOP, 2), round(j * HOP, 2)))
            i = j
        else:
            i += 1
    return runs


def validate(cues, n_words):
    """区间必须在范围内、从前到后、互不重叠。返回提示列表（不致命的）。"""
    last, warns = -1, []
    for k, c in enumerate(cues):
        if not c.get("w") or not c.get("en") or "zh" not in c:
            raise ValueError(f"第 {k} 行缺 w / en / zh")
        for a, b in c["w"]:
            if not (last < a <= b < n_words):
                raise ValueError(f"第 {k} 行区间 [{a},{b}] 越界、倒序或与前面重叠")
            last = b
        if len(c["en"]) > 48:
            warns.append(f"第 {k} 行英文 {len(c['en'])} 个字符，可能折成三行：{c['en']}")
    return warns


def cut_segments(words, cues, db, pre=0.10, post=0.14, sentence_extra=0.16, max_pause=0.45, gap_check=0.8):
    """保留的词 → 要保留的时间段 [[开始秒, 结束秒], ...]。"""
    dur = len(db) * HOP
    top = np.percentile(db, 95)
    runs, short = silence_runs(db, 0.15), silence_runs(db, 0.05)

    def quietest(lo, hi):
        lo = max(0, int(lo / HOP))
        hi = min(len(db), max(lo + 1, int(hi / HOP)))
        return (lo + int(db[lo:hi].argmin())) * HOP

    def offset(p):                       # 词 p 在哪结束：它开始之后的第一段静音
        t = words[p][1]
        nxt = words[p + 1][1] if p + 1 < len(words) else dur
        cand = [r for r in runs if t + 0.12 <= r[0] < nxt + 0.04]
        return (cand[0] if cand else None), quietest(max(t + 0.08, nxt - 0.14), nxt + 0.02)

    def onset(q):                        # 词 q 在哪开始：结尾离它时间戳最近的那段静音
        t = words[q][1]
        prev = words[q - 1][1] if q else -1.0
        cand = [r for r in short if max(prev + 0.12, t - 0.6) < r[1] <= t + 0.2]
        best = min(cand, key=lambda r: abs(r[1] - t)) if cand else None
        dip = quietest(max(prev + 0.1, t - 0.15), t + 0.05)
        if best and t - best[1] > 0.22 and db[min(len(db) - 1, int(dip / HOP))] < top - 22:
            best = None                  # 静音和词之间还有声音：前面粘了一个 uh，改从最安静处下刀
        return best, dip

    kept = [(i, c) for c in cues for a, b in c["w"] for i in range(a, b + 1)]
    r0, t0 = onset(kept[0][0])
    segs = [[max(r0[0], r0[1] - pre) if r0 else t0, None]]
    for (p, cp), (q, cq) in zip(kept, kept[1:]):
        adjacent = q == p + 1
        if adjacent and words[q][1] - words[p][1] <= gap_check:
            continue                     # 连着说的两个词，不用看
        (re_, te), (rs, ts) = offset(p), onset(q)
        e_sp, s_sp = (re_[0] if re_ else te), (rs[1] if rs else ts)
        if adjacent and s_sp - e_sp <= max_pause:
            continue                     # 自然的短停顿，原样保留
        extra = sentence_extra if cp is not cq and cp["en"].rstrip()[-1:] in SENTENCE_END else 0
        e = min(e_sp + post + extra, re_[1]) if re_ else te
        s = max(s_sp - pre, rs[0]) if rs else ts
        if adjacent and s <= e:
            continue
        segs[-1][1] = e
        segs.append([max(s, e) if adjacent else s, None])
    rl, tl = offset(kept[-1][0])
    segs[-1][1] = min(rl[0] + post + sentence_extra, rl[1]) if rl else tl
    return segs


def snap(segs, fps):
    """对齐到帧：[[起始帧, 结束帧(不含)], ...]；相隔不到 3 帧的并成一段，短于 3 帧的丢掉。"""
    fr = []
    for s, e in segs:
        a, b = round(s * fps), round(e * fps)
        if fr and a - fr[-1][1] <= 2:
            fr[-1][1] = max(b, fr[-1][1])
        elif b - a >= 3:
            fr.append([a, b])
    return fr


class Timeline:
    """原片时间 → 成片时间。"""

    def __init__(self, fr, fps):
        self.fr, self.fps = fr, fps
        self.starts = np.concatenate([[0], np.cumsum([b - a for a, b in fr])]).astype(int)
        self.frames = int(self.starts[-1])
        self.seconds = self.frames / fps

    def out(self, t):
        f = t * self.fps
        for (a, b), o in zip(self.fr, self.starts):
            if f < a:
                return o / self.fps
            if f < b:
                return (o + f - a) / self.fps
        return self.seconds


def cue_times(words, cues, tl, lead=0.06):
    """每行字幕从它第一个词出现前一点开始，显示到下一行开始。"""
    t0 = [tl.out(words[c["w"][0][0]][1] - lead) for c in cues]
    t0[0] = 0.0
    return t0, t0[1:] + [tl.seconds]


def zoom_spans(cues, t0, t1):
    """镜头推近的时间段：每说完一句切换一次。"""
    spans, on, start = [], False, t0[0]
    for c, _, b in zip(cues, t0, t1):
        if c["en"].rstrip()[-1:] in SENTENCE_END:
            if on:
                spans.append([round(start, 3), round(b, 3)])
            on, start = not on, b
    return spans


def ass_time(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def build_ass(cues, t0, t1, width, height, font, en_size, zh_size, margin_v):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: EN,{font},{en_size},&H00FFFFFF,&H00FFFFFF,&H30000000,&H80000000,1,0,0,0,100,100,0,0,1,{en_size / 20:.1f},1.2,2,70,70,{margin_v},1
Style: ZH,{font},{zh_size},&H0082E4FF,&H0082E4FF,&H30000000,&H80000000,1,0,0,0,100,100,1,0,1,{zh_size / 18:.1f},1.2,2,70,70,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    clean = lambda s: s.replace("\n", " ").replace("{", "(").replace("}", ")")
    body = "".join(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},EN,,0,0,0,,{clean(c['en'])}\\N{{\\rZH}}{clean(c['zh'])}\n"
                   for c, a, b in zip(cues, t0, t1))
    return head + body


def cut_voice(a, fr, fps, sr, fade_s=0.006):
    """按同一份帧区间切人声；每段两端 6ms 淡入淡出，接缝不爆音。长度与画面严格相等。"""
    fade = int(fade_s * sr)
    ramp = np.linspace(0, 1, fade)[:, None]
    parts = []
    for f0, f1 in fr:
        n = (f1 - f0) * sr // fps
        p = a[f0 * sr // fps: f0 * sr // fps + n].copy()
        p = np.pad(p, ((0, n - len(p)), (0, 0)))
        p[:fade] *= ramp
        p[-fade:] *= ramp[::-1]
        parts.append(p)
    return np.concatenate(parts)


def default_font():
    # 字体文件随 skill 带在 assets/fonts/，render.py 默认把它交给 libass，所以各平台都用这个家族名
    return "Noto Sans SC"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src", help="原片")
    ap.add_argument("--work")
    ap.add_argument("--size", help="成片尺寸，默认竖屏 1080x1920 / 横屏 1920x1080")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--zoom", type=float, default=1.05, help="每句切换一次的推近倍数，1 关闭")
    ap.add_argument("--zoom-y", type=float, default=0.42, help="推近时画面中心的纵向位置（0 顶 1 底）")
    ap.add_argument("--max-pause", type=float, default=0.45, help="短于它的停顿原样保留")
    ap.add_argument("--font", default=default_font())
    ap.add_argument("--en-size", type=int)
    ap.add_argument("--zh-size", type=int)
    ap.add_argument("--margin-v", type=int, help="字幕离底边的距离，竖屏默认避开平台按钮区")
    a = ap.parse_args()
    work = a.work or os.path.join(os.path.dirname(os.path.abspath(a.src)), "_koubo")
    words, cues = load(f"{work}/words.json"), load(f"{work}/edit.json")
    for w in validate(cues, len(words)):
        print("提示:", w, file=sys.stderr)
    info = probe_video(a.src)
    portrait = info["height"] >= info["width"]
    width, height = map(int, a.size.split("x")) if a.size else ((1080, 1920) if portrait else (1920, 1080))
    unit = min(width, height) / 1080
    en_size = a.en_size or round((64 if portrait else 58) * unit)
    zh_size = a.zh_size or round((54 if portrait else 50) * unit)
    margin_v = a.margin_v if a.margin_v is not None else round((440 if portrait else 70) * unit)

    db = energy_db(pcm(a.src, 16000, 1)[:, 0])
    fr = snap(cut_segments(words, cues, db, max_pause=a.max_pause), a.fps)
    tl = Timeline(fr, a.fps)
    t0, t1 = cue_times(words, cues, tl)
    with open(f"{work}/subs.ass", "w", encoding="utf-8") as f:
        f.write(build_ass(cues, t0, t1, width, height, a.font, en_size, zh_size, margin_v))
    write_wav(f"{work}/voice.wav", cut_voice(pcm(a.src, 48000, 2), fr, a.fps, 48000), 48000)
    save(f"{work}/plan.json", {
        "src": os.path.abspath(a.src), "fps": a.fps, "width": width, "height": height,
        "segments": fr, "out_seconds": tl.seconds, "zoom": a.zoom, "zoom_y": a.zoom_y,
        "zoom_in": zoom_spans(cues, t0, t1) if a.zoom > 1 else [], "transfer": info["transfer"]})
    if info["transfer"] in ("arib-std-b67", "smpte2084"):
        print("提示: 原片是 HDR，直接转出来颜色会发灰；先在相册里导出 SDR 版本，或关掉手机的 HDR 视频再拍。", file=sys.stderr)
    print(f"{info['duration']:.1f}s → {tl.seconds:.1f}s（剪掉 {info['duration'] - tl.seconds:.1f}s），"
          f"{len(fr)} 段，{len(cues)} 行字幕 → {work}")


if __name__ == "__main__":
    main()
