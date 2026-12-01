<h1 align="center">koubo-autocut</h1>

<p align="center"><b>简体中文</b> | <a href="README.en.md">English</a></p>

<p align="center">
  <b>把一条对着镜头说英语的口播原片，剪成可以直接发布的成片。</b><br>
  自动剪掉三种卡顿：长停顿、“呃、嗯”这类语气词（uh / um），以及口误后重说的半句话。再配一段很轻的 BGM，烧录中英双语字幕。<br>
  你只需要录、确认几个专有名词、听一遍成片。
</p>

<p align="center">
  听写用的是 <b>NVIDIA Parakeet TDT 0.6B v2</b>：6 亿参数的英语语音识别模型，约 480MB，<b>完全在你自己的电脑上运行</b>。<br>
  它给出每个词的时间戳，并且把 uh / um 原样写出来，这两点是整个剪辑流程的基础。声音不上传，不需要 API 密钥，不花钱。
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

---

## 它是怎么工作的

口播里的卡顿有三种，以这句原话为例：

> I'm excited **to talk… to** tell you that… *(停两秒)* **uh** I'm going to start a brand new channel

| 卡顿 | 例子里是哪一段 | 靠找静音能剪掉吗 |
|:--|:--|:--|
| 长停顿 | 停的那两秒 | 能 |
| 语气词 | uh | 不能，它有声音 |
| 口误后重说 | "to talk… to"：本来想说 talk，改口说了 tell，前半句作废 | 不能，它是正常的说话声 |

多数自动剪辑工具在**时间轴**上找静音然后删掉，只能解决第一种。后两种得先知道说的是什么词。

koubo-autocut 在**词**上做决定：

1. **Parakeet TDT 0.6B v2** 在本地把语音转成词表：每个词带开始时间，uh / um 也原样写出来。
2. 你的 AI agent（Claude Code、Codex 等）读词表，判断哪些词留、哪些词剪，同时写出每一行的英文字幕和中文翻译。这份清单就是 `edit.json`。
3. 脚本把「保留的词」换算成剪切点。时间戳只用来定位，真正下刀的位置是到波形里找的静音，并对齐到帧。
4. 画面、人声、字幕都从同一份清单推出来，所以天然对齐；想改哪里，改清单里的一行再重跑就行。


## 工作流

<p align="center">
  <img alt="koubo-autocut 工作流：原片 → 本地语音识别转写成词表 → agent 写编辑清单 → 脚本算剪切点 → 再听一遍自检，有出入回去改清单 → BGM 和混音 → 渲染烧字幕 → 成片" src="docs/workflow.png" width="100%">
</p>

| 步骤 | 做什么 | 产出（`_koubo/` 下） |
|:--|:--|:--|
| **0&nbsp;提需求**<br><sub>你</sub> | 原片路径、成片放哪、BGM 用自己的还是合成 | — |
| **1&nbsp;转写**<br><sub>`transcribe.py`</sub> | Parakeet TDT 0.6B v2 本地识别（经 sherpa-onnx），带词级时间戳，保留 uh / um | `words.json` |
| **2&nbsp;编辑清单**<br><sub>agent</sub> | 决定保留哪些词，写英文字幕和中文翻译 | `edit.json` |
| **3&nbsp;剪切点**<br><sub>`plan.py`</sub> | 到波形里找词头词尾，对齐到帧；切出人声、生成字幕 | `plan.json` `voice.wav` `subs.ass` |
| **3.5&nbsp;自检**<br><sub>`check.py`</sub> | 把剪好的人声再识别一遍，对照有没有切掉词、漏剪 uh | 差异表 |
| **4&nbsp;BGM**<br><sub>`bgm.py`</sub> | 可选：合成一段原创的轻柔垫乐，没有版权问题 | `bgm.wav` |
| **5&nbsp;混音**<br><sub>`mix.py`</sub> | 人声定到 -16 LUFS，音乐压在人声下 21 dB | `mix.m4a` |
| **6&nbsp;渲染**<br><sub>`render.py`</sub> | 选帧、每句轻微推近遮掩跳剪、烧字幕、合音频 | 成片 mp4 |
| **7&nbsp;确认**<br><sub>你</sub> | 听一遍，确认专有名词，要调就说 | — |

## 安装

需要 [uv](https://docs.astral.sh/uv/) 和带 libass 的 ffmpeg（macOS：`brew install uv ffmpeg`）。Python 依赖写在每个脚本头里，第一次运行自动装。

```bash
# Claude Code
npx skills add BeenLi/koubo-autocut -a claude-code

# Codex（装到当前项目的 .agents/skills/；加 -g 装到全局）
npx skills add BeenLi/koubo-autocut -a codex

# 其他 agent（Cursor、Gemini CLI …）：-a 换成对应的名字

# 想自己改代码：克隆后把 skills/koubo-autocut 软链到你的 agent 的 skills 目录
git clone https://github.com/BeenLi/koubo-autocut.git
ln -s "$PWD/koubo-autocut/skills/koubo-autocut" ~/.claude/skills/koubo-autocut   # Claude Code
ln -s "$PWD/koubo-autocut/skills/koubo-autocut" ~/.agents/skills/koubo-autocut   # Codex
```

仓库里的 `.claude-plugin/marketplace.json` 是 Claude Code 插件市场专用的：Claude Code 用户也可以 `/plugin marketplace add BeenLi/koubo-autocut`，再 `/plugin install koubo-autocut@koubo-autocut`。Codex 没有这条装法，用上面的 `npx skills add … -a codex`。

这个 skill 不依赖某一家的模型：`SKILL.md` 是通用的 Agent Skills 格式，脚本是普通的 Python 加 ffmpeg，语音识别在本地。
剪哪些词、中文怎么译由 agent 背后的模型判断，所以换一个模型，剪法和译文会有差别。
目前实际跑通过的组合：Claude Code（Claude 模型），以及 Codex CLI 0.162.1 + gpt-6.1-sol（2026-12-01，用一段 45 秒原片从转写一路跑到成片）。其他模型没有测过，第一次用时请把成片和字幕都过一遍。

第一次转写会下载 Parakeet TDT 0.6B v2（int8 量化版，约 480MB）到 `~/.cache/koubo-autocut/`，之后全程离线。4 分钟的视频在普通 CPU 上十几秒转完。

## 使用

在 Claude Code 或 Codex 里说：

> 帮我剪这条口播：~/Videos/vlog02/原片/原片.MOV，成片放到旁边的「成片」文件夹，BGM 你来配。

agent 会依次跑完上面的步骤，最后告诉你成片在哪、从多长剪到多长，并列出它听不准的专有名词（人名、学校、平台名）请你确认。

想自己一步步跑也可以：

```bash
S=skills/koubo-autocut/scripts
uv run --script $S/transcribe.py 原片.MOV          # 打印带编号的词表
# 写 原片旁边的 _koubo/edit.json
uv run --script $S/plan.py 原片.MOV
uv run --script $S/check.py --work _koubo
uv run --script $S/bgm.py --work _koubo
uv run --script $S/mix.py --work _koubo
uv run --script $S/render.py --work _koubo --out 成片.mp4
```

### edit.json 长什么样

```json
[
  {"w": [[6, 8], [11, 13]], "en": "I'm excited to tell you that", "zh": "我很兴奋地告诉大家"},
  {"w": [[14, 21]],         "en": "I'm starting a brand new channel.", "zh": "我要开一个全新的频道"}
]
```

每一项是一行字幕。`w` 是保留的词编号区间，没列进去的词被剪掉。上面第一行跳过了 9、10 两个词，也就是说了一半的 "to talk"。
以 `. ? !` 结尾的行表示一句话说完：句间会多留一口气，镜头也在这里切换推近。

### 常调的几样

| 想要 | 怎么调 |
|:--|:--|
| 音乐更轻 / 更响 | `mix.py --gap 26` / `--gap 16`，再 `render.py --join-only` |
| 用自己的曲子 | `mix.py --music 曲子.mp3` |
| 不要音乐 | `mix.py --no-music` |
| 节奏更松弛 / 更紧凑 | `plan.py --max-pause 0.7` / `0.3` |
| 不要镜头推近 | `plan.py --zoom 1` |
| 字幕大小、位置 | `plan.py --en-size 72 --zh-size 60 --margin-v 500` |
| 换字体 | `plan.py --font "PingFang SC"`，字体不在系统里时加 `render.py --fontsdir <目录>` |
| 横屏 | 自动识别；也可以 `plan.py --size 1920x1080` |

字幕默认用随 skill 自带的思源黑体粗体（Noto Sans SC Bold，[SIL OFL](skills/koubo-autocut/assets/fonts/OFL.txt)）：英文白色在上，中文暖黄在下。不依赖系统字体，在哪台机器上出来都一样。

## 已知的限制

- 目前只做英语口播（识别模型是英语的）。
- 个别紧紧粘在词上的 uh 剪不干净。
- HDR 原片没有做色调映射，会提示你先导出 SDR 版本。
- agent 听不到声音：BGM 的质感、剪切处顺不顺，需要你自己听一遍。

背后的原因和踩过的坑见 [`references/pitfalls.md`](skills/koubo-autocut/references/pitfalls.md)。

## 开发

```bash
./run_tests.sh        # 不需要语音识别模型；本机有 ffmpeg 时多跑一条端到端
```

## 相关项目

[jianying-autocut](https://github.com/BeenLi/jianying-autocut)：把一整个文件夹的旅行 / vlog 素材按故事剪成剪映草稿。它管「从一堆素材里讲一个故事」，koubo-autocut 管「把一条对镜头讲话的视频剪干净」。

## 许可

MIT
