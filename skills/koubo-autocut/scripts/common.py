"""各脚本共用：读写音频、读写 JSON、找 ffmpeg。"""
import json
import shutil
import subprocess
import sys
import wave

import numpy as np


def need(tool):
    if not shutil.which(tool):
        sys.exit(f"找不到 {tool}：先装 ffmpeg（macOS: brew install ffmpeg）")
    return tool


def pcm(path, sr, ch):
    """任意音视频文件 → float32 数组 (采样数, 声道数)。"""
    raw = subprocess.run([need("ffmpeg"), "-v", "error", "-i", path, "-vn", "-f", "f32le",
                          "-ac", str(ch), "-ar", str(sr), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch)


def write_wav(path, a, sr):
    a = np.atleast_2d(a.T).T if a.ndim == 1 else a
    with wave.open(str(path), "wb") as w:
        w.setnchannels(a.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


def wav_seconds(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def probe_video(path):
    """宽、高（已按旋转校正）、帧率、时长、传递特性。"""
    out = subprocess.run([need("ffprobe"), "-v", "error", "-select_streams", "v:0", "-of", "json",
                          "-show_entries", "stream=width,height,r_frame_rate,color_transfer:stream_side_data=rotation"
                          ":stream_tags=rotate:format=duration", path], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    rot = 0
    for sd in s.get("side_data_list", []):
        rot = int(sd.get("rotation", rot) or 0)
    rot = int(s.get("tags", {}).get("rotate", rot) or 0)
    w, h = s["width"], s["height"]
    if abs(rot) % 180 == 90:
        w, h = h, w
    num, _, den = s.get("r_frame_rate", "30/1").partition("/")
    return {"width": w, "height": h, "fps": float(num) / float(den or 1),
            "duration": float(j["format"]["duration"]), "transfer": s.get("color_transfer", "")}
