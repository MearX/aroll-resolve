#!/bin/bash
set -eu
cd "$(dirname "$0")"
dest="$HOME/Library/Application Support/ARollV3"
menu="$HOME/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility"
for file in runtime.json work/lm/bin/python work/hf/hub work/ARollSound work/ARollVision /opt/homebrew/bin/ffprobe; do
  if [ ! -e "$file" ]; then echo "缺少 $file，请先按 README 配置环境并构建。" >&2; exit 1; fi
done
test -x work/lm/bin/python
test -x ARollPanel.app/Contents/MacOS/ARollPanel
test -x /opt/homebrew/bin/ffmpeg
mkdir -p "$dest/work" "$menu"
for file in bridge.py timeline3.py ar2board.py ar2types.py runtime.json analyze.py selection.py transcribe.py phrases.py candidates.py align.py takeplan.py cutter.py;do cp "$file" "$dest/";done
ditto ARollPanel.app "$dest/ARollPanel.app"
cp work/ARollVision work/ARollSound "$dest/work/"
for name in lm hf;do
  if [ -L "$dest/work/$name" ]; then unlink "$dest/work/$name"; fi
  ln -s "$PWD/work/$name" "$dest/work/$name"
done
cp "口播工作台 V3.py" "$menu/口播工作台 V3.py"
echo "已安装。请在达芬奇工作区 → 脚本里选择口播工作台 V3。"
