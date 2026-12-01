# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "sherpa-onnx"]
# ///
"""第 1 步 语音识别 → words.json（[[词, 开始秒], ...]），并打印带编号的词表

用法: uv run --script transcribe.py <视频或音频> [--work <目录>] [--show]

用 sherpa-onnx 跑 NVIDIA Parakeet TDT 0.6B v2（英语）：全程本地，带词级时间戳，
而且会把 uh / um / mm 原样写出来，正好用来定位卡顿。模型约 480MB，
第一次运行时从 GitHub release 下载到 ~/.cache/koubo-autocut/。
--show 只重新打印已有的 words.json。
"""
import argparse
import os
import sys
import tarfile
import urllib.request

import numpy as np

from common import load, pcm, save

MODEL = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{MODEL}.tar.bz2"
CACHE = os.path.expanduser("~/.cache/koubo-autocut")
SR = 16000


def model_dir(cache=CACHE):
    d = os.path.join(cache, MODEL)
    if not os.path.exists(os.path.join(d, "tokens.txt")):
        os.makedirs(cache, exist_ok=True)
        tar = d + ".tar.bz2"
        print(f"下载语音识别模型（约 480MB，只下一次）→ {cache}", file=sys.stderr)
        urllib.request.urlretrieve(URL, tar)
        with tarfile.open(tar) as t:
            t.extractall(cache)
        os.remove(tar)
    return d


def split_points(a, sr=SR, lo_s=18, hi_s=28):
    """长音频切成 18–28 秒一段，每次都切在这个窗口里最安静的地方。返回采样点下标。"""
    hop = sr // 50
    e = np.abs(a[:len(a) // hop * hop]).reshape(-1, hop).mean(1)
    cuts = [0]
    while cuts[-1] + (hi_s + 2) * sr < len(a):
        lo, hi = (cuts[-1] + lo_s * sr) // hop, (cuts[-1] + hi_s * sr) // hop
        cuts.append(int(lo + np.convolve(e[lo:hi], np.ones(15) / 15, "same").argmin()) * hop)
    cuts.append(len(a))
    return cuts


def tokens_to_words(tokens, stamps, offset=0.0):
    """子词 → 词：以空格开头的子词起一个新词，时间取第一个子词的。"""
    words = []
    for k, (tok, ts) in enumerate(zip(tokens, stamps)):
        if tok.startswith(" ") or k == 0:
            words.append([tok.strip(), round(ts + offset, 2)])
        else:
            words[-1][0] += tok
    return [w for w in words if w[0]]


def transcribe(a, threads=4):
    import sherpa_onnx
    d = model_dir()
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=f"{d}/encoder.int8.onnx", decoder=f"{d}/decoder.int8.onnx", joiner=f"{d}/joiner.int8.onnx",
        tokens=f"{d}/tokens.txt", model_type="nemo_transducer", num_threads=threads)
    cuts, words = split_points(a), []
    for s, t in zip(cuts, cuts[1:]):
        st = rec.create_stream()
        st.accept_waveform(SR, a[s:t])
        rec.decode_stream(st)
        words += tokens_to_words(st.result.tokens, st.result.timestamps, s / SR)
    return words


def show(words, gap=0.9):
    """每行一个气口：[开始秒 与上一个词的间隔] 编号:词 ..."""
    lines, line = [], ""
    for i, (t, s) in enumerate(words):
        g = s - words[i - 1][1] if i else s
        if g > gap and line:
            lines.append(line)
            line = ""
        if not line:
            line = f"[{s:6.1f}s +{g:.1f}] "
        line += f"{i}:{t} "
    return "\n".join(lines + [line])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("media")
    ap.add_argument("--work", help="工作目录，默认 <素材所在目录>/_koubo")
    ap.add_argument("--out", help="直接指定输出文件（自检时用）")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    work = a.work or os.path.join(os.path.dirname(os.path.abspath(a.media)), "_koubo")
    out = a.out or os.path.join(work, "words.json")
    if a.show:
        print(show(load(out)))
        return
    os.makedirs(os.path.dirname(out), exist_ok=True)
    words = transcribe(pcm(a.media, SR, 1)[:, 0])
    save(out, words)
    print(show(words))
    print(f"\n{len(words)} 个词 → {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
