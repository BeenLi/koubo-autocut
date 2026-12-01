import numpy as np

from transcribe import SR, show, split_points, tokens_to_words


def test_tokens_to_words():
    toks, ts = [" Hel", "lo", ",", " my", " fri", "end", "."], [0.1, 0.2, 0.3, 0.5, 0.8, 0.9, 1.0]
    assert tokens_to_words(toks, ts, 10) == [["Hello,", 10.1], ["my", 10.5], ["friend.", 10.8]]


def test_first_token_without_space_starts_a_word():
    assert tokens_to_words(["So", " yes"], [0.0, 0.4]) == [["So", 0.0], ["yes", 0.4]]


def test_split_points_cut_in_the_quiet(make_speech):
    a = make_speech([(0, 20.0), (21.0, 45.0), (46.0, 70.0)], 70.0)
    cuts = split_points(a)
    assert cuts[0] == 0 and cuts[-1] == len(a)
    assert 20.0 <= cuts[1] / SR <= 21.0 and 45.0 <= cuts[2] / SR <= 46.0
    assert all(b - a <= 30 * SR for a, b in zip(cuts, cuts[1:]))


def test_short_audio_is_one_piece():
    assert split_points(np.zeros(SR * 10, np.float32)) == [0, SR * 10]


def test_show_breaks_lines_at_pauses():
    out = show([["Hi", 0.5], ["there", 0.9], ["uh", 3.0]])
    assert out.splitlines() == ["[   0.5s +0.5] 0:Hi 1:there ", "[   3.0s +2.1] 2:uh "]
