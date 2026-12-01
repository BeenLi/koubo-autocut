<h1 align="center">koubo-autocut</h1>

<p align="center"><a href="README.md">简体中文</a> | <b>English</b></p>

<p align="center">
  <b>Turn a raw talking-to-camera take in English into a video you can post.</b><br>
  Cuts pauses, "uh / um" and false starts, adds a soft music bed, and burns in English + Chinese subtitles.<br>
  You record, confirm a few proper nouns, and listen once.
</p>

<p align="center">
  Speech recognition is <b>NVIDIA Parakeet TDT 0.6B v2</b>: a 600M-parameter English model, about 480 MB, <b>running entirely on your own machine</b>.<br>
  It returns a timestamp for every word and writes "uh / um" as spoken. The whole edit is built on those two things. Nothing is uploaded, no API key, no cost.
</p>

<p align="center">
  <img alt="macOS / Linux" src="https://img.shields.io/badge/macOS%20%2F%20Linux-111111?style=flat-square">
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white"></a>
  <img alt="ffmpeg" src="https://img.shields.io/badge/ffmpeg-libass-007808?style=flat-square">
  <img alt="NVIDIA Parakeet TDT 0.6B v2" src="https://img.shields.io/badge/ASR-Parakeet%20TDT%200.6B%20v2-76B900?style=flat-square&logo=nvidia&logoColor=white">
  <img alt="Claude Code skill" src="https://img.shields.io/badge/Claude%20Code-skill-bf4520?style=flat-square">
  <img alt="Codex compatible" src="https://img.shields.io/badge/Codex-compatible-10a37f?style=flat-square">
  <a href="https://github.com/BeenLi/koubo-autocut/actions/workflows/test.yml"><img alt="test" src="https://img.shields.io/github/actions/workflow/status/BeenLi/koubo-autocut/test.yml?branch=main&style=flat-square&label=test"></a>
  <a href="./LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License-MIT-1F6FEB?style=flat-square"></a>
</p>

*Koubo* (口播) is the Chinese word for a video where one person talks straight to the camera.

---

## How it works

A talking-head take stumbles in three ways. Take this line as spoken:

> I'm excited **to talk… to** tell you that… *(two seconds of nothing)* **uh** I'm going to start a brand new channel

| Stumble | Where it is above | Can silence detection remove it? |
|:--|:--|:--|
| Long pause | the two seconds of nothing | Yes |
| Filler | "uh" | No, it is a sound |
| False start | "to talk… to": the speaker began one phrase, switched to "tell", and the first attempt is dead | No, it is ordinary speech |

Most auto-editors look for silence on the **timeline** and delete it, which only handles the first kind. The other two require knowing which words were said.

koubo-autocut decides on **words** instead:

1. **Parakeet TDT 0.6B v2** turns speech into a word list locally: every word with its start time, fillers included.
2. Your AI agent (Claude Code, Codex, …) reads the word list, decides which words stay, and writes each subtitle line in English with a Chinese translation. That list is `edit.json`.
3. A script turns "kept words" into cut points. Timestamps only locate the word; the actual cut lands in the nearest silence found in the waveform, snapped to a frame.
4. Picture, voice and subtitles are all derived from that one list, so they stay aligned. To change something, edit one line and rerun.

## Workflow

<p align="center">
  <img alt="koubo-autocut workflow: raw take → local speech recognition produces a word list → the agent writes the edit list → scripts place the cuts → self-check by re-listening, loop back if needed → music and mix → render with burned-in subtitles → final cut" src="docs/workflow.en.png" width="100%">
</p>

| Step | What happens | Output (in `_koubo/`) |
|:--|:--|:--|
| **0&nbsp;Brief**<br><sub>you</sub> | Source path, where the result goes, your own music or a generated bed | — |
| **1&nbsp;Transcribe**<br><sub>`transcribe.py`</sub> | Parakeet TDT 0.6B v2 running locally (via sherpa-onnx), word timestamps, keeps "uh / um" | `words.json` |
| **2&nbsp;Edit list**<br><sub>agent</sub> | Chooses the words to keep, writes EN subtitles and ZH translation | `edit.json` |
| **3&nbsp;Cut points**<br><sub>`plan.py`</sub> | Finds word edges in the waveform, snaps to frames; cuts the voice, writes subtitles | `plan.json` `voice.wav` `subs.ass` |
| **3.5&nbsp;Self-check**<br><sub>`check.py`</sub> | Re-transcribes the cut voice and diffs it against the intended words | diff table |
| **4&nbsp;Music**<br><sub>`bgm.py`</sub> | Optional: synthesizes an original soft bed, so there is no licensing question | `bgm.wav` |
| **5&nbsp;Mix**<br><sub>`mix.py`</sub> | Voice at -16 LUFS, music 21 dB under it | `mix.m4a` |
| **6&nbsp;Render**<br><sub>`render.py`</sub> | Selects frames, a slight punch-in per sentence to soften jump cuts, burns subtitles, muxes audio | final mp4 |
| **7&nbsp;Review**<br><sub>you</sub> | Listen once, confirm proper nouns, ask for changes | — |

## Install

Requires [uv](https://docs.astral.sh/uv/) and an ffmpeg build with libass (macOS: `brew install uv ffmpeg`). Python dependencies are declared in each script header and installed on first run.

```bash
# Claude Code
npx skills add BeenLi/koubo-autocut -a claude-code

# Codex (into .agents/skills/ in the current project; add -g for global)
npx skills add BeenLi/koubo-autocut -a codex

# Other agents (Cursor, Gemini CLI, …): pass their name to -a

# To hack on it: clone, then symlink skills/koubo-autocut into your agent's skills directory
git clone https://github.com/BeenLi/koubo-autocut.git
ln -s "$PWD/koubo-autocut/skills/koubo-autocut" ~/.claude/skills/koubo-autocut   # Claude Code
ln -s "$PWD/koubo-autocut/skills/koubo-autocut" ~/.agents/skills/koubo-autocut   # Codex
```

`.claude-plugin/marketplace.json` is for the Claude Code plugin marketplace only: Claude Code users can also run `/plugin marketplace add BeenLi/koubo-autocut`, then `/plugin install koubo-autocut@koubo-autocut`. Codex has no equivalent; use `npx skills add … -a codex` above.

Nothing here depends on one vendor's model: `SKILL.md` is the common Agent Skills format, the scripts are plain Python plus ffmpeg, and speech recognition runs locally.
Which words to cut and how the Chinese reads are the judgment of the model behind your agent, so results vary by model.
Run end to end so far: Claude Code (Claude models), and Codex CLI 0.162.1 with gpt-6.1-sol (2026-12-01, a 45-second take from transcription to final render). Other models are untested; on first use, watch the cut and read the subtitles once.

The first transcription downloads Parakeet TDT 0.6B v2 (int8-quantized, about 480 MB) to `~/.cache/koubo-autocut/`. After that everything runs offline. A 4-minute video transcribes in well under a minute on an ordinary CPU.

## Usage

In Claude Code or Codex:

> Edit this talking-head video: ~/Videos/vlog02/raw.MOV. Put the result next to it and pick the music yourself.

The agent runs the steps above, then tells you where the result is, how much was cut, and which proper nouns it could not hear clearly.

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
- The agent cannot hear. Whether the music feels right and the cuts sound smooth is for you to judge.

The reasons behind the design are in [`references/pitfalls.md`](skills/koubo-autocut/references/pitfalls.md) (Chinese).

## Development

```bash
./run_tests.sh        # no speech model needed; runs one end-to-end test when ffmpeg is present
```

## Related

[jianying-autocut](https://github.com/BeenLi/jianying-autocut) turns a whole folder of travel / vlog footage into a story-driven JianYing draft. That one tells a story from many clips; this one cleans up a single take.

## License

MIT
