#!/usr/bin/env bash
# 用法：./install.sh          安装到 Claude Code（~/.claude/skills）
#       ./install.sh codex    安装到 Codex（~/.codex/skills）
set -e
case "${1:-claude}" in
  codex) DEST="$HOME/.codex/skills" ;;
  *)     DEST="$HOME/.claude/skills" ;;
esac
mkdir -p "$DEST"
cd "$(dirname "$0")/skills"
for d in */; do
  rm -rf "$DEST/${d%/}"
  cp -R "$d" "$DEST/"
  echo "已安装 ${d%/}"
done
echo "完成：共 $(ls -d */ | wc -l) 个 Skill → $DEST"
