#!/bin/bash
# aCtive status line (Claude Code): name and version in the logo's colors, the aCtive project of
# the current folder, and whether the shared SSH connection to MSU HPCC is open (local socket
# check, no network round trip). Set by cteq-active with --settings (plugins cannot set it).
cat > /dev/null                                   # Claude Code sends session JSON on stdin
AGENT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION=$(cat "$AGENT/VERSION" 2>/dev/null || echo "?")
d="${CLAUDE_PROJECT_DIR:-$PWD}"; PROJECT=""
while [ -n "$d" ] && [ "$d" != "/" ]; do
  if [ -f "$d/.active/project.json" ]; then
    PROJECT=$(sed -n 's/.*"name": *"\([^"]*\)".*/\1/p' "$d/.active/project.json" | head -1); break
  fi
  d=$(dirname "$d")
done
if ssh -o ControlPath="$HOME/.ssh/cm-%r@%h:%p" -O check hpcc.msu.edu > /dev/null 2>&1; then
  HPCC=$'\033[38;2;120;200;120mHPCC connected\033[0m'
else
  HPCC=$'\033[38;2;150;150;150mHPCC not connected\033[0m'
fi
P=${PROJECT:+$'\033[38;2;220;220;220m'"project: $PROJECT"$'\033[0m · '}
printf '\033[1;38;2;242;153;74maCtive\033[0m \033[38;2;138;175;250mv%s\033[0m · %s%s\n' "$VERSION" "$P" "$HPCC"
