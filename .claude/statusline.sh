#!/bin/bash
# aCtive status line (Claude Code): name and version in the logo's colors, and whether the
# shared SSH connection to MSU HPCC is open (local socket check, no network round trip).
cat > /dev/null                                   # Claude Code sends session JSON on stdin
DIR="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
VERSION=$(cat "$DIR/VERSION" 2>/dev/null || echo "?")
if ssh -o ControlPath="$HOME/.ssh/cm-%r@%h:%p" -O check hpcc.msu.edu > /dev/null 2>&1; then
  HPCC=$'\033[38;2;120;200;120mHPCC connected\033[0m'
else
  HPCC=$'\033[38;2;150;150;150mHPCC not connected\033[0m'
fi
printf '\033[1;38;2;242;153;74maCtive\033[0m \033[38;2;138;175;250mv%s\033[0m · %s\n' "$VERSION" "$HPCC"
