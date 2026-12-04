#!/bin/sh
set -eu
cd "$(dirname "$0")"

mkdir -p .agents/skills
for skill in plot-pdfs epump-analysis epump-run l2-sensitivity; do
    source_dir=".claude/skills/$skill"
    link=".agents/skills/$skill"
    if [ ! -r "$source_dir/SKILL.md" ]; then
        echo "Missing $source_dir/SKILL.md" >&2
        exit 1
    fi
    if [ -L "$link" ] && [ "$link" -ef "$source_dir" ]; then
        continue
    fi
    if [ -e "$link" ] || [ -L "$link" ]; then
        echo "Existing path requires review: $link" >&2
        exit 1
    fi
    ln -s "../../$source_dir" "$link"
done

# Both clients accept the same SessionStart command hook.
mkdir -p .codex
hooks=.codex/hooks.json
if [ -L "$hooks" ] && [ "$hooks" -ef .claude/settings.json ]; then
    exit 0
fi
if [ -e "$hooks" ] || [ -L "$hooks" ]; then
    echo "Existing $hooks requires review. Merge the SessionStart hook from .claude/settings.json." >&2
    exit 1
fi
ln -s ../.claude/settings.json "$hooks"
