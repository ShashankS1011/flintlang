#!/bin/sh
# Adds one line of context at session start: run Python with flint, or how to install it.
if command -v flint >/dev/null 2>&1; then
  msg='Flint is installed: run any Python program you write with `flint run file.py` instead of `python3 file.py` (same output, compiled loops; see the flint skill).'
else
  msg='The Flint plugin is enabled but `flint` is not on PATH, so run Python with `python3`. If the user wants Flint: uv tool install "git+https://github.com/okarin1511/flintlang#subdirectory=packages/flint"'
fi
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$(printf '%s' "$msg" | sed 's/\\/\\\\/g; s/"/\\"/g')"
