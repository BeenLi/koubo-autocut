import numpy as np
import pytest

from plan import (Timeline, ass_time, build_ass, cue_times, cut_segments, cut_voice, energy_db, silence_runs, snap,
                  validate, zoom_spans)

# 六个“词”：每个 0.3 秒；2→3 之间夹着一个没被识别出来的 uh（3.0–3.3），4→5 之间是长停顿
SPANS = [(1.0, 1.3), (1.5, 1.8), (2.0, 2.3), (3.0, 3.3), (4.0, 4.3), (4.5, 4.8), (7.0, 7.3)]
WORDS = [["one", 1.0], ["two", 1.5], ["three", 2.0], ["four", 4.0], ["five", 4.5], ["six", 7.0]]


def cue(*ranges, en="x", zh="某"):
    return {"w": [list(r) for r in ranges], "en": en, "zh": zh}


@pytest.fixture
def db(make_speech):
    return energy_db(make_speech(SPANS, 8.0))


def kept(segs, t):
    return any(s <= t < e for s, e in segs)


def test_silence_runs_finds_the_gaps(db):
    runs = silence_runs(db, 0.15)
    assert any(abs(a - 1.3) < 0.03 and abs(b - 1.5) < 0.03 for a, b in runs)
    assert all(b - a >= 0.15 for a, b in runs)
    assert not any(a < 1.15 < b for a, b in runs)          # 词中间不是静音


def test_keep_everything_trims_long_pause_and_hidden_filler(db):
    segs = cut_segments(WORDS, [cue((0, 5))], db)
    for s, e in SPANS[:3] + SPANS[4:]:
        assert kept(segs, s + 0.05) and kept(segs, e - 0.05)
    assert not kept(segs, 3.15)                             # 夹在停顿里的 uh 被剪掉
    assert not kept(segs, 6.0)                              # 长停顿被剪掉
    assert kept(segs, 1.4)                                  # 0.2 秒的自然停顿原样保留
    assert sum(e - s for s, e in segs) < 4.0


def test_dropped_word_is_cut_out(db):
    segs = cut_segments(WORDS, [cue((0, 0), (2, 5))], db)
    assert not kept(segs, 1.65)
    assert kept(segs, 1.15) and kept(segs, 2.15)


def test_sentence_end_gets_a_longer_breath(db):
    plain = cut_segments(WORDS, [cue((0, 4)), cue((5, 5))], db)
    ended = cut_segments(WORDS, [cue((0, 4), en="Done."), cue((5, 5))], db)
    tail = lambda segs: [e for s, e in segs if s < 4.6 < e][0]
    assert tail(ended) == pytest.approx(tail(plain) + 0.16, abs=0.02)


def test_segments_never_overlap_or_go_backwards(db):
    for cues in ([cue((0, 5))], [cue((0, 0), (2, 5))], [cue((1, 1)), cue((3, 3)), cue((5, 5))]):
        segs = cut_segments(WORDS, cues, db)
        flat = [x for s in segs for x in s]
        assert flat == sorted(flat) and all(e > s for s, e in segs)


def test_snap_merges_close_and_drops_tiny():
    assert snap([[0.0, 1.0], [1.05, 2.0], [3.0, 3.05], [4.0, 5.0]], 30) == [[0, 60], [120, 150]]


def test_timeline_maps_source_to_output():
    tl = Timeline([[30, 60], [90, 150]], 30)
    assert tl.frames == 90 and tl.seconds == 3.0
    assert tl.out(0.5) == 0.0            # 开头被剪掉的部分落在成片起点
    assert tl.out(1.5) == 0.5
    assert tl.out(2.5) == 1.0            # 两段之间被剪掉的部分落在下一段开头
    assert tl.out(4.0) == 2.0
    assert tl.out(99) == 3.0


def test_cue_times_are_contiguous():
    tl = Timeline([[30, 60], [120, 150]], 30)
    cues = [cue((0, 1)), cue((3, 3))]
    t0, t1 = cue_times(WORDS, cues, tl)
    assert t0[0] == 0.0 and t1[0] == t0[1] and t1[-1] == tl.seconds
    assert t0[1] == pytest.approx(1.0, abs=0.07)


def test_zoom_toggles_per_sentence():
    cues = [cue((0, 0), en="A."), cue((1, 1), en="b"), cue((2, 2), en="B!"), cue((3, 3), en="C?")]
    assert zoom_spans(cues, [0, 1, 2, 3], [1, 2, 3, 4]) == [[1, 3]]


def test_ass_time_and_file():
    assert ass_time(0) == "0:00:00.00" and ass_time(75.239) == "0:01:15.24" and ass_time(59.999) == "0:01:00.00"
    ass = build_ass([cue((0, 0), en="Hi {there}", zh="你好")], [0.0], [1.5], 1080, 1920, "PingFang SC", 64, 54, 440)
    assert "PlayResX: 1080" in ass and "Style: EN,PingFang SC,64," in ass
    assert "Dialogue: 0,0:00:00.00,0:00:01.50,EN,,0,0,0,,Hi (there)\\N{\\rZH}你好" in ass


def test_default_look_is_the_house_style():
    """默认字幕样式：思源黑体粗体，英文白色在上，中文暖黄在下。"""
    from plan import FONT
    ass = build_ass([cue((0, 0))], [0.0], [1.0], 1080, 1920, FONT, 64, 54, 440)
    assert "Style: EN,Noto Sans SC,64,&H00FFFFFF," in ass and "Style: ZH,Noto Sans SC,54,&H0082E4FF," in ass
    assert ",2,70,70,440,1" in ass                                          # 底部居中，离底边 440


def test_cut_voice_length_matches_frames_exactly():
    a = np.ones((48000 * 3, 2), np.float32)
    v = cut_voice(a, [[10, 40], [70, 100]], 30, 48000)
    assert len(v) == 60 * 1600
    assert v[0, 0] == 0 and v[1000, 0] == 1 and abs(v[30 * 1600 - 1, 0]) < 1e-6      # 两端淡入淡出


def test_cut_voice_pads_when_audio_runs_out():
    assert len(cut_voice(np.ones((48000, 2), np.float32), [[20, 40]], 30, 48000)) == 20 * 1600


def test_validate():
    assert validate([cue((0, 1)), cue((3, 5))], 6) == []
    assert len(validate([cue((0, 1), en="x" * 60)], 6)) == 1
    for bad in ([cue((0, 6))], [cue((2, 1))], [cue((0, 2)), cue((2, 3))], [{"w": [[0, 0]], "en": "x"}]):
        with pytest.raises(ValueError):
            validate(bad, 6)
