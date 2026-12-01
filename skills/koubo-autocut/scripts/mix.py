# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""第 5 步 混音：人声定到 -16 LUFS，音乐压在人声下面 → mix.m4a

用法: uv run --script mix.py --work <目录> [--music <曲子>] [--gap 21] [--no-music]

--music 默认用 W/bgm.wav；曲子比成片短会循环，开头淡入 1.5 秒、结尾淡出 3 秒。
--gap 是音乐比人声低多少分贝：21 是「很轻」，16 明显一些，26 几乎听不见。

只用固定增益，不用 ffmpeg 的 loudnorm：它是动态的，会让底噪忽大忽小，
而且在滤镜链里会吃掉结尾约 3 秒，成片就比画面短了。
"""
import argparse
import os
import subprocess

from common import need, wav_seconds

VOICE_CHAIN = "highpass=f=80,afftdn=nr=8:nf=-45,acompressor=threshold=-22dB:ratio=3:attack=10:release=200"


def lufs(path, af="anull"):
    err = subprocess.run([need("ffmpeg"), "-hide_banner", "-i", path, "-af", af + ",ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return parse_lufs(err)


def parse_lufs(err):
    return float(err.rsplit("I:", 1)[1].split("LUFS")[0])


def filtergraph(gain_voice, gain_music, seconds):
    """有音乐时两路相加；alimiter 必须 level=false，否则它会把整体音量再拉高。"""
    v = f"[0:a]{VOICE_CHAIN},volume={gain_voice:.2f}dB"
    if gain_music is None:
        return v + ",alimiter=limit=0.8:level=false[a]"
    return (f"{v}[v];[1:a]volume={gain_music:.2f}dB,afade=t=in:d=1.5,afade=t=out:st={max(0, seconds - 3):.2f}:d=3[b];"
            f"[v][b]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.8:level=false[a]")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", required=True)
    ap.add_argument("--music")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--target", type=float, default=-16.0)
    ap.add_argument("--gap", type=float, default=21.0)
    a = ap.parse_args()
    voice, out = f"{a.work}/voice.wav", f"{a.work}/mix.m4a"
    music = None if a.no_music else (a.music or f"{a.work}/bgm.wav")
    if music and not os.path.exists(music):
        raise SystemExit(f"找不到音乐 {music}：先跑 bgm.py，或用 --music 指定，或加 --no-music")
    seconds = wav_seconds(voice)
    gv = a.target - lufs(voice, VOICE_CHAIN)
    gm = a.target - a.gap - lufs(music) if music else None
    cmd = [need("ffmpeg"), "-y", "-v", "error", "-i", voice]
    if music:
        cmd += ["-stream_loop", "-1", "-i", music]
    cmd += ["-filter_complex", filtergraph(gv, gm, seconds), "-map", "[a]", "-t", f"{seconds:.3f}",
            "-ar", "48000", "-c:a", "aac", "-b:a", "192k", out]
    subprocess.run(cmd, check=True)
    print(f"人声 {gv:+.1f} dB" + (f"，音乐 {gm:+.1f} dB" if music else "，无音乐") + f"，{seconds:.1f}s → {out}")


if __name__ == "__main__":
    main()
