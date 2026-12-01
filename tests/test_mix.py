from mix import filtergraph, parse_lufs


def test_parse_lufs_takes_the_summary():
    err = "t: 1 M: -20.0 S: -21 I: -30.1 LUFS\n  Integrated loudness:\n    I:         -28.6 LUFS\n    Threshold: -39 LUFS\n"
    assert parse_lufs(err) == -28.6


def test_filtergraph_with_music():
    fg = filtergraph(12.6, -19.9, 142.0)
    assert "volume=12.60dB[v]" in fg and "volume=-19.90dB" in fg and "afade=t=out:st=139.00:d=3" in fg
    assert "normalize=0" in fg and "level=false" in fg and "loudnorm" not in fg


def test_filtergraph_voice_only():
    fg = filtergraph(3.0, None, 10.0)
    assert "amix" not in fg and fg.endswith("alimiter=limit=0.8:level=false[a]")
