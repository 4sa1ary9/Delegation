#!/bin/sh
# Symlink the Delegation skill and workers into the current HOME.
set -eu

usage() {
  cat <<'EOF'
Usage: scripts/install.sh [--with-skill-links]

Creates symlinks only:
  ~/.skills/delegation    -> this repository
  ~/.local/bin/*-worker   -> ~/.skills/delegation/bin/*-worker

With --with-skill-links, also creates optional skill discovery links:
  ~/.agents/skills/delegation
  ~/.claude/skills/delegation
  ~/.gemini/config/skills/delegation

Existing files, directories and unrelated symlinks are never overwritten.
EOF
}

WITH_SKILL_LINKS=0
for arg in "$@"; do
  case "$arg" in
    --with-skill-links) WITH_SKILL_LINKS=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "install.sh: unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

: "${HOME:?HOME is not set}"
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
SKILLS_DIR="$HOME/.skills"
SKILL_LINK="$SKILLS_DIR/delegation"
BIN_DIR="$HOME/.local/bin"
WORKERS="codex claude opencode agy"
set --
if [ "$WITH_SKILL_LINKS" -eq 1 ]; then
  set -- "$HOME/.agents/skills" "$HOME/.claude/skills" "$HOME/.gemini/config/skills"
fi

# Check every destination before making the first link.
link_to() {
  if [ -L "$2" ] && [ "$(readlink "$2")" = "$1" ]; then
    return
  fi
  if [ -e "$2" ] || [ -L "$2" ]; then
    echo "install.sh: refusing to overwrite $2" >&2
    exit 1
  fi
  if [ "$phase" = install ]; then
    mkdir -p "$(dirname -- "$2")"
    ln -s "$1" "$2"
    echo "linked  $2 -> $1"
  fi
}

for phase in check install; do
  if ! [ "$SKILL_LINK" -ef "$ROOT" ]; then
    link_to "$ROOT" "$SKILL_LINK"
  fi
  for worker in $WORKERS; do
    link_to "$SKILL_LINK/bin/$worker-worker" "$BIN_DIR/$worker-worker"
  done
  for dir in "$@"; do
    link_to "$SKILL_LINK" "$dir/delegation"
  done
done
