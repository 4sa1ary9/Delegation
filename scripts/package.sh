#!/bin/sh
# Build a release tarball from a committed Git ref.
set -eu

usage() {
  cat <<'EOF'
Usage: scripts/package.sh [VERSION] [REF]

Example:
  scripts/package.sh 0.2.0 v0.2.0

Writes dist/delegation-<VERSION>.tar.gz from REF (default: HEAD) using git archive.
Uncommitted working tree changes are not included.
EOF
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
esac

VERSION=${1:-0.2.0}
REF=${2:-HEAD}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
OUT="$ROOT/dist/delegation-$VERSION.tar.gz"

case "$VERSION" in
  ''|*/*|*..*) echo "package.sh: invalid version: $VERSION" >&2; exit 2 ;;
esac

if ! git -C "$ROOT" rev-parse --verify --quiet "$REF" >/dev/null; then
  echo "package.sh: unknown git ref: $REF" >&2
  exit 1
fi

mkdir -p "$ROOT/dist"
git -C "$ROOT" archive --format=tar.gz --prefix="delegation-$VERSION/" -o "$OUT" "$REF"
echo "$OUT"
