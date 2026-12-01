#!/bin/sh
# 跑全部测试（不需要语音识别模型；有 ffmpeg 时多跑一条端到端）
cd "$(dirname "$0")" && exec uv run -q --with pytest --with numpy pytest tests -q "$@"
