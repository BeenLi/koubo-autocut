import json
import shutil
import subprocess
import sys
import os

import pytest

from render import chunks_of, commands, filtergraph, join_args

PLAN = {"src": "/v/a b.mov", "fps": 30, "width": 1080, "height": 1920, "zoom": 1.05, "zoom_y": 0.42,
        "segments": [[30, 60], [90, 150], [3000, 3060]], "zoom_in": [[1.0, 3.0]], "out_seconds": 5.0}
SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "skills", "koubo-autocut", "scripts")


def test_chunks_of():
    assert chunks_of(PLAN["segments"], 30, 0) == [[0, 1, 2]]
    assert chunks_of(PLAN["segments"], 30, 10) == [[0, 1], [2]]


def test_filtergraph_selects_frames_relative_to_chunk_start():
    fg = filtergraph(PLAN, [0, 1], 0.0)
    assert "fps=30,select='between(n,0,29)+between(n,60,119)'" in fg
    assert "overlay=enable='between(t,1.000,2.999)'" in fg and "scale=1134:2016" in fg and "crop=1080:1920:27:40" in fg
    assert fg.endswith("subtitles=subs.ass,setpts=PTS-STARTPTS,format=yuv420p[v]")


def test_later_chunk_carries_its_output_offset():
    fg = filtergraph(PLAN, [2], 3.0, fontsdir="fonts")
    assert "between(n,0,59)" in fg and "setpts='(N/30+3.00000)/TB'" in fg and "subtitles=subs.ass:fontsdir=fonts" in fg


def test_zoom_off():
    fg = filtergraph(dict(PLAN, zoom=1), [0], 0.0)
    assert "overlay" not in fg and "scale=1080:1920" in fg


def test_commands_seek_to_each_chunk():
    cmds = commands(PLAN, 10)
    assert len(cmds) == 2
    args = cmds[1][1]
    assert args[args.index("-ss") + 1] == "100.00000" and args[args.index("-i") + 1] == "/v/a b.mov"
    assert "setpts='(N/30+3.00000)/TB'" in cmds[1][0]
    assert args[args.index("-filter_complex") + 1] == cmds[1][0]        # 滤镜内联：新旧 ffmpeg 都认
    assert "-filter_complex_script" not in args
    assert join_args(2, "mix.m4a", "/o/x.mp4")[-1] == "/o/x.mp4"
    assert "-shortest" not in join_args(2, "mix.m4a", "/o/x.mp4")          # 会丢最后一帧


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="需要 ffmpeg")
def test_end_to_end_lengths_match(tmp_path):
    """合成一段 12 秒的片子，走 plan → mix → render（分块），成片的画面和声音都等于 plan 算出的时长。"""
    src, work = tmp_path / "原 片.mp4", tmp_path / "_koubo"
    work.mkdir()
    beeps = "+".join(f"between(t,{s},{s + 0.4})" for s in (1, 1.6, 2.2, 5, 5.6, 9, 9.6))
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=540x960:r=30:d=12", "-f", "lavfi", "-i",
                    f"aevalsrc='0.3*sin(2*PI*220*t)*({beeps})+0.0005*random(0)':d=12:s=48000",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(src)], check=True)
    words = [["a", 1.0], ["b", 1.6], ["c", 2.2], ["d", 5.0], ["e", 5.6], ["f", 9.0], ["g", 9.6]]
    cues = [{"w": [[0, 2]], "en": "A b c.", "zh": "一"}, {"w": [[5, 6]], "en": "F g.", "zh": "二"}]
    (work / "words.json").write_text(json.dumps(words))
    (work / "edit.json").write_text(json.dumps(cues, ensure_ascii=False))
    run = lambda *a: subprocess.run([sys.executable, *a], check=True, cwd=SCRIPTS)
    run("plan.py", str(src), "--work", str(work), "--size", "540x960")
    plan = json.loads((work / "plan.json").read_text())
    assert 2.0 < plan["out_seconds"] < 4.5 and len(plan["segments"]) == 2
    run("mix.py", "--work", str(work), "--no-music")
    out = tmp_path / "成片" / "o.mp4"
    run("render.py", "--work", str(work), "--out", str(out), "--chunk-span", "4", "--preset", "ultrafast")
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_entries", "stream=codec_type,duration,width",
                                   str(out)], capture_output=True, text=True, check=True).stdout)
    frames = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                             "stream=nb_read_packets", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
    assert int(frames.strip().strip(",")) == sum(b - a for a, b in plan["segments"])   # 一帧不多一帧不少
    dur = {s["codec_type"]: float(s["duration"]) for s in j["streams"]}
    assert (work / "fonts" / "NotoSansSC-Bold.ttf").exists()               # 自带字体被带进工作目录
    assert dur["video"] == pytest.approx(plan["out_seconds"], abs=0.04)
    # 只换混音：--join-only 可以直接重拼；分块方式变了就必须拒绝，否则会拼出缺段的成片
    run("render.py", "--work", str(work), "--out", str(out), "--chunk-span", "4", "--join-only")
    bad = subprocess.run([sys.executable, "render.py", "--work", str(work), "--out", str(out), "--join-only"],
                         cwd=SCRIPTS, capture_output=True, text=True)
    assert bad.returncode != 0 and "join-only" in bad.stderr
    assert dur["audio"] == pytest.approx(plan["out_seconds"], abs=0.06)
