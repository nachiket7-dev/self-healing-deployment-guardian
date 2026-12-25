#!/usr/bin/env bash
# Installs Hallmark (https://github.com/Nutlope/hallmark), the design skill this project's UI follows,
# so Claude Code, Codex, Cursor and OpenCode read it when you ask them to build or change UI.
#
#   bash scripts/setup-hallmark.sh            install for every harness it finds, on this machine
#   bash scripts/setup-hallmark.sh --local    only fetch it into ./.hallmark-skill (used by `npm run slop`)
#
# --local uses one fixed commit, so a change in Hallmark cannot break CI. Move HALLMARK_COMMIT on purpose.
set -euo pipefail
cd "$(dirname "$0")/.."
HALLMARK_COMMIT=04977e15f3dfd6ee4b74c887dac3eb52665d6c92

if [[ "${1:-}" == "--local" ]]; then
  if [[ ! -d .hallmark-skill ]]; then
    tmp=$(mktemp -d)
    git init -q "$tmp"
    for attempt in 1 2 3; do
      # Give up on a connection that stalls for 20 seconds, instead of waiting for minutes.
      git -C "$tmp" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=20 fetch -q --depth 1 https://github.com/Nutlope/hallmark.git "$HALLMARK_COMMIT" && break
      [[ $attempt == 3 ]] && { echo "Could not download Hallmark after 3 attempts." >&2; exit 1; }
      sleep 3
    done
    git -C "$tmp" checkout -q FETCH_HEAD
    mv "$tmp" .hallmark-skill
  fi
  echo "Ready in .hallmark-skill. Run: npm --prefix frontend run slop"
  exit 0
fi

npx skills add nutlope/hallmark -g
echo
echo "Installed. In Claude Code, ask for UI work normally; DESIGN.md at the repo root locks this project's system."
echo "Check your work with: npm --prefix frontend run slop"
