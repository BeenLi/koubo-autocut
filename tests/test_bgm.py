import numpy as np

from bgm import SR, synth


def test_synth_shape_and_level():
    a = synth(6.0)
    assert a.shape == (6 * SR, 2)
    assert 0.5 < np.abs(a).max() <= 0.71
    assert not np.allclose(a[:, 0], a[:, 1])               # 立体声


def test_seed_changes_the_melody():
    assert np.array_equal(synth(4.0, seed=1), synth(4.0, seed=1))
    assert not np.array_equal(synth(4.0, seed=1), synth(4.0, seed=2))
