#!/bin/bash
# aCtive status line (Claude Code): name and version in the logo's colors, the aCtive project of
# the current folder, and two HPCC indicators. Set by cteq-active with --settings (plugins cannot set it).
#   HPCC connected / not connected : the shared SSH connection to MSU HPCC is open (local socket check).
#   HPCC software                  : that connection can read the group's software folder and the ePump
#                                    image saved by `active-hpcc connect` (default /mnt/research/CT25NLO/software).
# The software check is a remote `test` over the open connection, so it runs in the background, at most every
# 5 minutes, and its answer is cached in $ACTIVE_HOME/hpcc_software ("<epoch> ok|no"); the line never waits on it.
# `active-hpcc connect` and `active-hpcc status` refresh the cache as well.
cat > /dev/null                                   # Claude Code sends session JSON on stdin
AGENT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION=$(cat "$AGENT/VERSION" 2>/dev/null || echo "?")
case "$VERSION" in *b[0-9]*) VERSION="$VERSION (beta)" ;; esac
d="${CLAUDE_PROJECT_DIR:-$PWD}"; PROJECT=""
while [ -n "$d" ] && [ "$d" != "/" ]; do
  if [ -f "$d/.active/project.json" ]; then
    PROJECT=$(sed -n 's/.*"name": *"\([^"]*\)".*/\1/p' "$d/.active/project.json" | head -1); break
  fi
  d=$(dirname "$d")
done

GREEN=$'\033[38;2;120;200;120m'; GREY=$'\033[38;2;150;150;150m'; RED=$'\033[38;2;230;110;100m'; RESET=$'\033[0m'
HOME_DIR="${ACTIVE_HOME:-$HOME/.active}"
CACHE="$HOME_DIR/hpcc_software"
HOST=hpcc.msu.edu
CP="$HOME/.ssh/cm-%r@%h:%p"

if ssh -o ControlPath="$CP" -O check "$HOST" > /dev/null 2>&1; then
  HPCC="${GREEN}HPCC connected${RESET}"
  checked=""; state=""; [ -f "$CACHE" ] && read -r checked state < "$CACHE"
  now=$(date +%s)
  if [ -z "$checked" ] || [ $((now - checked)) -ge 300 ]; then
    # folder and image from ~/.active/hpcc.json, if `active-hpcc connect` saved them
    folder=$(sed -n 's/.*"folder": *"\([^"]*\)".*/\1/p' "$HOME_DIR/hpcc.json" 2> /dev/null | head -1)
    sif=$(sed -n 's/.*"sif": *"\([^"]*\)".*/\1/p' "$HOME_DIR/hpcc.json" 2> /dev/null | head -1)
    folder=${folder:-/mnt/research/CT25NLO/software}
    test_cmd="test -r '$folder' && test -x '$folder'"
    [ -n "$sif" ] && test_cmd="$test_cmd && test -r '$sif'"
    mkdir -p "$HOME_DIR" && echo "$now ${state:-unknown}" > "$CACHE"     # one check at a time
    ( if ssh -o ControlPath="$CP" -o ControlMaster=no -o BatchMode=yes -o ConnectTimeout=10 "$HOST" \
           "$test_cmd" < /dev/null > /dev/null 2>&1; then r=ok; else r=no; fi
      echo "$(date +%s) $r" > "$CACHE" ) > /dev/null 2>&1 &
  fi
  case "$state" in
    ok) SOFT="${GREEN}HPCC software${RESET}" ;;
    no) SOFT="${RED}no HPCC software access${RESET}" ;;
    *)  SOFT="${GREY}HPCC software: checking${RESET}" ;;
  esac
else
  HPCC="${GREY}HPCC not connected${RESET}"
  SOFT="${GREY}HPCC software: unknown${RESET}"
fi
P=${PROJECT:+$'\033[38;2;220;220;220m'"project: $PROJECT"$'\033[0m · '}
printf '\033[1;38;2;242;153;74maCtive\033[0m \033[38;2;138;175;250mv%s\033[0m · %s%s · %s\n' "$VERSION" "$P" "$HPCC" "$SOFT"
