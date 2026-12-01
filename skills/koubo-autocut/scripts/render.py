# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""第 6 步 渲染成片：按 plan.json 选帧、推近、烧字幕，合上 mix.m4a

用法: uv run --script render.py --work <目录> --out <成片.mp4> [--chunk-span 0] [--emit] [--crf 20]

默认一次渲染完。--chunk-span 90 把原片按每 90 秒一块分开渲染再无损拼接，
给有单次运行时限的环境用；--emit 不运行，只在 W 里写 render.sh（bash render.sh 0|1|…|join <成片>），
方便拿到另一台机器或受限的 shell 里逐块跑。

画面和声音对齐的办法：先 fps= 统一成恒定帧率（手机录的是可变帧率），再按帧号选取；
plan.py 切人声用的是同一组帧号，所以两边长度严格相等。
"""
import argparse
import os
import shlex
import shutil
import subprocess

from common import load, need

BUNDLED_FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts")


def stage_fonts(work):
    """把随 skill 带的字体拷进工作目录的 fonts/，返回相对路径（滤镜里不用处理带空格的绝对路径，--emit 的脚本也能整目录搬走）。"""
    dst = os.path.join(work, "fonts")
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(BUNDLED_FONTS):
        if name.lower().endswith((".ttf", ".otf")):
            shutil.copy2(os.path.join(BUNDLED_FONTS, name), dst)
    return "fonts"


def chunks_of(fr, fps, span):
    """把片段分组，每组在原片上的跨度不超过 span 秒（0 = 不分）。"""
    if not span:
        return [list(range(len(fr)))]
    out, cur = [], []
    for k, (_, f1) in enumerate(fr):
        if cur and (f1 - fr[cur[0]][0]) / fps > span:
            out.append(cur)
            cur = []
        cur.append(k)
    return out + [cur]


def filtergraph(plan, ks, out_offset, subs="subs.ass", fontsdir=None):
    """一块的滤镜链。ks 是这一块包含的片段下标，out_offset 是这一块在成片里的起始秒。"""
    fr, fps, w, h = plan["segments"], plan["fps"], plan["width"], plan["height"]
    base = fr[ks[0]][0]
    sel = "+".join(f"between(n,{fr[k][0] - base},{fr[k][1] - base - 1})" for k in ks)
    # setpts 加上偏移，让字幕滤镜和推近开关看到的是成片时间
    f = f"[0:v]fps={fps},select='{sel}',setpts='(N/{fps}+{out_offset:.5f})/TB'"
    zoom, spans = plan.get("zoom", 1), plan.get("zoom_in", [])
    if zoom > 1 and spans:
        en = "+".join(f"between(t,{a:.3f},{b - 0.001:.3f})" for a, b in spans)
        zw, zh = int(w * zoom / 2) * 2, int(h * zoom / 2) * 2
        f += (f",split[p][q];[p]scale={w}:{h}:flags=lanczos[p1];"
              f"[q]scale={zw}:{zh}:flags=lanczos,crop={w}:{h}:{(zw - w) // 2}:{int((zh - h) * plan.get('zoom_y', 0.42))}[q1];"
              f"[p1][q1]overlay=enable='{en}'")
    else:
        f += f",scale={w}:{h}:flags=lanczos"
    sub = f"subtitles={subs}" + (f":fontsdir={fontsdir}" if fontsdir else "")
    return f + f",{sub},setpts=PTS-STARTPTS,format=yuv420p[v]"


def commands(plan, span, crf=20, preset="fast", fontsdir=None):
    """[(滤镜文本, ffmpeg 参数)]，每块一条；路径都相对工作目录。"""
    fr, fps = plan["segments"], plan["fps"]
    starts, acc = [], 0
    for a, b in fr:
        starts.append(acc)
        acc += b - a
    out = []
    for n, ks in enumerate(chunks_of(fr, fps, span)):
        base = fr[ks[0]][0]
        length = (fr[ks[-1]][1] - base) / fps + 0.5
        fg = filtergraph(plan, ks, starts[ks[0]] / fps, fontsdir=fontsdir)
        out.append((fg, ["-y", "-v", "error", "-ss", f"{base / fps:.5f}", "-t", f"{length:.3f}", "-i", plan["src"], "-an",
                         "-filter_complex_script", f"chunk{n:02d}.txt", "-map", "[v]", "-r", str(fps),
                         "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
                         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", f"chunk{n:02d}.mp4"]))
    return out


def join_args(n, audio, out):
    return ["-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-i", audio,
            "-map", "0:v", "-map", "1:a", "-c", "copy", "-shortest", "-movflags", "+faststart", out]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", help="成片路径（--emit 时在 join 那一步给）")
    ap.add_argument("--chunk-span", type=float, default=0)
    ap.add_argument("--emit", action="store_true")
    ap.add_argument("--join-only", action="store_true", help="画面没变、只换了混音时用：跳过渲染，直接重新拼接")
    ap.add_argument("--crf", type=int, default=20)
    ap.add_argument("--preset", default="fast")
    ap.add_argument("--src", help="原片换了位置（比如换一台机器渲染）时覆盖 plan.json 里的路径")
    ap.add_argument("--fontsdir", help="放字体文件的目录；默认用 skill 自带的 Noto Sans SC Bold（拷到工作目录 fonts/）")
    a = ap.parse_args()
    plan = load(f"{a.work}/plan.json")
    if a.src:
        plan["src"] = a.src
    fontsdir = a.fontsdir or stage_fonts(a.work)
    cmds = commands(plan, a.chunk_span, a.crf, a.preset, fontsdir)
    audio = "mix.m4a" if os.path.exists(f"{a.work}/mix.m4a") else "voice.wav"
    for n, (fg, _) in enumerate(cmds):
        with open(f"{a.work}/chunk{n:02d}.txt", "w", encoding="utf-8") as f:
            f.write(fg)
    with open(f"{a.work}/list.txt", "w") as f:
        f.write("".join(f"file 'chunk{n:02d}.mp4'\n" for n in range(len(cmds))))
    if a.emit:
        lines = ["#!/bin/bash", "set -e", 'cd "$(dirname "$0")"', 'case "$1" in']
        lines += [f"{n}) ffmpeg {shlex.join(args)} ;;" for n, (_, args) in enumerate(cmds)]
        lines += [f'join) ffmpeg {shlex.join(join_args(len(cmds), audio, "OUT")).replace("OUT", chr(34) + "$2" + chr(34))} ;;', "esac"]
        with open(f"{a.work}/render.sh", "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"{len(cmds)} 块 → {a.work}/render.sh（依次 bash render.sh 0 … {len(cmds) - 1}，再 bash render.sh join <成片>）")
        return
    if not a.out:
        ap.error("要给 --out")
    ff = need("ffmpeg")
    for n, (_, args) in enumerate(cmds):
        if a.join_only and os.path.exists(f"{a.work}/chunk{n:02d}.mp4"):
            continue
        print(f"渲染第 {n + 1}/{len(cmds)} 块 …", flush=True)
        subprocess.run([ff] + args, check=True, cwd=a.work)
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run([ff] + join_args(len(cmds), audio, out), check=True, cwd=a.work)
    print(f"成片 {plan['out_seconds']:.1f}s → {out}")


if __name__ == "__main__":
    main()
