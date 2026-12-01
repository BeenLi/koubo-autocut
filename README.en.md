<h1 align="center">koubo-autocut</h1>

<p align="center"><a href="README.md">简体中文</a> | <b>English</b></p>

<p align="center">
  <b>Turn a raw talking-to-camera take in English into a video you can post.</b><br>
  Cuts pauses, "uh / um" and false starts, adds a soft music bed, and burns in English + Chinese subtitles.<br>
  You record, confirm a few proper nouns, and listen once.
</p>

<p align="center">
  <img alt="macOS / Linux" src="https://img.shields.io/badge/macOS%20%2F%20Linux-111111?style=flat-square">
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <img alt="ffmpeg" src="https://img.shields.io/badge/ffmpeg-libass-007808?style=flat-square">
  <img alt="Claude Code skill" src="https://img.shields.io/badge/Claude%20Code-skill-bf4520?style=flat-square">
  <a href="https://github.com/BeenLi/koubo-autocut/actions/workflows/test.yml"><img alt="test" src="https://img.shields.io/github/actions/workflow/status/BeenLi/koubo-autocut/test.yml?branch=main&style=flat-square&label=test"></a>
  <a href="./LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License-MIT-1F6FEB?style=flat-square"></a>
</p>

*Koubo* (口播) is the Chinese word for a video where one person talks straight to the camera.

---

## How it works

Most auto-editors look for silence on the **timeline** and delete it. That removes pauses, but not a false start like "to talk… to tell you", because nothing there is silent.

koubo-autocut decides on **words** instead:

1. Local speech recognition returns every word with its start time, fillers included.
2. Claude reads the word list, decides which words stay, and writes each subtitle line in English with a Chinese translation. That list is `edit.json`.
3. A script turns "kept words" into cut points. Timestamps only locate the word; the actual cut lands in the nearest silence found in the waveform, snapped to a frame.
4. Picture, voice and subtitles are all derived from that one list, so they stay aligned. To change something, edit one line and rerun.

## Workflow

| Step | What happens | Output (in `_koubo/`) |
|:--|:--|:--|
| **0&nbsp;Brief**<br><sub>you</sub> | Source path, where the result goes, your own music or a generated bed | — |
| **1&nbsp;Transcribe**<br><sub>`transcribe.py`</sub> | Local ASR with word timestamps; keeps "uh / um" | `words.json` |
| **2&nbsp;Edit list**<br><sub>Claude</sub> | Chooses the words to keep, writes EN subtitles and ZH translation | `edit.json` |
| **3&nbsp;Cut points**<br><sub>`plan.py`</sub> | Finds word edges in the waveform, snaps to frames; cuts the voice, writes subtitles | `plan.json` `voice.wav` `subs.ass` |
| **3.5&nbsp;Self-check**<br><sub>`check.py`</sub> | Re-transcribes the cut voice and diffs it against the intended words | diff table |
| **4&nbsp;Music**<br><sub>`bgm.py`</sub> | Optional: synthesizes an original soft bed, so there is no licensing question | `bgm.wav` |
| **5&nbsp;Mix**<br><sub>`mix.py`</sub> | Voice at -16 LUFS, music 21 dB under it | `mix.m4a` |
| **6&nbsp;Render**<br><sub>`render.py`</sub> | Selects frames, a slight punch-in per sentence to soften jump cuts, burns subtitles, muxes audio | final mp4 |
| **7&nbsp;Review**<br><sub>you</sub> | Listen once, confirm proper nouns, ask for changes | — |

## Install

Requires [uv](https://docs.astral.sh/uv/) and an ffmpeg build with libass (macOS: `brew install uv ffmpeg`). Python dependencies are declared in each script header and installed on first run.

```bash
# Option 1: npx skills
npx skills add BeenLi/koubo-autocut -a claude-code

# Option 2: Claude Code plugin marketplace
/plugin marketplace add BeenLi/koubo-autocut
/plugin install koubo-autocut@koubo-autocut

# Option 3: clone and symlink (easiest to hack on)
git clone https://github.com/BeenLi/koubo-autocut.git
ln -s "$PWD/koubo-autocut/skills/koubo-autocut" ~/.claude/skills/koubo-autocut
```

The first transcription downloads a speech model of about 480 MB to `~/.cache/koubo-autocut/`. After that everything runs offline.

## Usage

In Claude Code:

> Edit this talking-head video: ~/Videos/vlog02/raw.MOV. Put the result next to it and pick the music yourself.

Claude runs the steps above, then tells you where the result is, how much was cut, and which proper nouns it could not hear clearly.

Or run it by hand:

```bash
S=skills/koubo-autocut/scripts
uv run --script $S/transcribe.py raw.MOV           # prints the numbered word list
# write _koubo/edit.json next to the source
uv run --script $S/plan.py raw.MOV
uv run --script $S/check.py --work _koubo
uv run --script $S/bgm.py --work _koubo
uv run --script $S/mix.py --work _koubo
uv run --script $S/render.py --work _koubo --out final.mp4
```

### What edit.json looks like

```json
[
  {"w": [[6, 8], [11, 13]], "en": "I'm excited to tell you that", "zh": "我很兴奋地告诉大家"},
  {"w": [[14, 21]],         "en": "I'm starting a brand new channel.", "zh": "我要开一个全新的频道"}
]
```

Each item is one subtitle line. `w` lists the word ranges to keep; everything else is cut. The first line above skips words 9 and 10, a half-said "to talk".
A line ending in `. ? !` closes a sentence: it gets a slightly longer breath, and the punch-in toggles there.

### Common adjustments

| You want | Change |
|:--|:--|
| Quieter / louder music | `mix.py --gap 26` / `--gap 16`, then `render.py --join-only` |
| Your own track | `mix.py --music track.mp3` |
| No music | `mix.py --no-music` |
| Looser / tighter pacing | `plan.py --max-pause 0.7` / `0.3` |
| No punch-in | `plan.py --zoom 1` |
| Subtitle size, position | `plan.py --en-size 72 --zh-size 60 --margin-v 500` |
| Another font | `plan.py --font "PingFang SC"`, plus `render.py --fontsdir <dir>` if it is not a system font |
| Landscape | Detected automatically, or `plan.py --size 1920x1080` |

Subtitles use the bundled Noto Sans SC Bold ([SIL OFL](skills/koubo-autocut/assets/fonts/OFL.txt)): English in white on top, Chinese in warm yellow below. No system font is needed, so the result looks the same on any machine.

## Known limits

- English speech only for now (the ASR model is English).
- A filler glued tightly onto a word sometimes survives.
- HDR sources are not tone-mapped; the script tells you to export an SDR copy first.
- Claude cannot hear. Whether the music feels right and the cuts sound smooth is for you to judge.

The reasons behind the design are in [`references/pitfalls.md`](skills/koubo-autocut/references/pitfalls.md) (Chinese).

## Development

```bash
./run_tests.sh        # no speech model needed; runs one end-to-end test when ffmpeg is present
```

## Related

[jianying-autocut](https://github.com/BeenLi/jianying-autocut) turns a whole folder of travel / vlog footage into a story-driven JianYing draft. That one tells a story from many clips; this one cleans up a single take.

## License

MIT
