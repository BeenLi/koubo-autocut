import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills", "koubo-autocut", "scripts"))

SR = 16000


def speech(spans, seconds, sr=SR, seed=0):
    """合成“语音”：spans 里的时间段是响的正弦，其余是很轻的底噪。"""
    rng = np.random.default_rng(seed)
    a = rng.normal(0, 0.0005, int(seconds * sr)).astype(np.float32)
    t = np.arange(len(a)) / sr
    for s, e in spans:
        m = (t >= s) & (t < e)
        a[m] += 0.2 * np.sin(2 * np.pi * 220 * t[m]).astype(np.float32)
    return a


@pytest.fixture
def make_speech():
    return speech
