#!/bin/sh
# Remove only the symlinks created by scripts/install.sh.
set -eu

usage() {
  cat <<'EOF'
Usage: scripts/uninstall.sh

Removes the symlinks created by scripts/install.sh when they still point to
this repository or to ~/.skills/delegation. Other files, directories and
unrelated symlinks are left untouched. Session state is not deleted.
EOF
}

for arg in "$@"; do
  case "$arg" in
    -h|--help) usage; exit 0 ;;
    *) echo "uninstall.sh: unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

: "${HOME:?HOME is not set}"
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
SKILL_LINK="$HOME/.skills/delegation"
BIN_DIR="$HOME/.local/bin"

# Different releases share the same link names. Only the active one owns them.
if ! [ "$SKILL_LINK" -ef "$ROOT" ]; then
  echo "skip    $ROOT is not the active installation"
  exit 0
fi

remove_link() {
  if [ -L "$1" ] && [ "$(readlink "$1")" = "$2" ]; then
    rm -f -- "$1"
    echo "removed $1"
  fi
}

for worker in codex claude opencode agy; do
  remove_link "$BIN_DIR/$worker-worker" "$SKILL_LINK/bin/$worker-worker"
done
for dir in "$HOME/.agents/skills" "$HOME/.claude/skills" "$HOME/.gemini/config/skills"; do
  remove_link "$dir/delegation" "$SKILL_LINK"
done
remove_link "$SKILL_LINK" "$ROOT"
