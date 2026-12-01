# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "sherpa-onnx"]
# ///
"""第 3.5 步 自检：把剪好的人声再识别一遍，和想保留的词对照

用法: uv run --script check.py --work <目录>

列出「多出来的」（漏剪的 uh、重复）和「少了的」（被切掉的词）。识别本身有出入，
个别同音词不同不用管；整词丢失、句子开头结尾缺字才需要回去改 edit.json。
"""
import argparse
import difflib
import re

from common import load, pcm
from transcribe import SR, transcribe

FILLERS = {"uh", "um", "mm", "hmm", "er", "ah"}


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def compare(want, heard):
    """返回 [(类型, 想要的, 听到的)]，类型 extra / missing / differ。"""
    a, b = [norm(w) for w in want], [norm(w) for w in heard]
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "insert":
            out.append(("extra", "", " ".join(heard[j1:j2])))
        elif tag == "delete":
            out.append(("missing", " ".join(want[i1:i2]), ""))
        elif tag == "replace":
            out.append(("differ", " ".join(want[i1:i2]), " ".join(heard[j1:j2])))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    words, cues = load(f"{a.work}/words.json"), load(f"{a.work}/edit.json")
    want = [words[i][0] for c in cues for x, y in c["w"] for i in range(x, y + 1)]
    heard = [w for w, _ in transcribe(pcm(f"{a.work}/voice.wav", SR, 1)[:, 0])]
    diffs = compare(want, heard)
    label = {"extra": "多出来", "missing": "少了  ", "differ": "不一样"}
    for tag, w, h in diffs:
        note = "  ← 漏剪的语气词" if tag == "extra" and set(map(norm, h.split())) <= FILLERS else ""
        print(f"{label[tag]}  {w or '—':30s} → {h or '—'}{note}")
    print(f"\n想保留 {len(want)} 个词，听到 {len(heard)} 个，{len(diffs)} 处不同")


if __name__ == "__main__":
    main()
