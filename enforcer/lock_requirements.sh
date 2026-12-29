#!/usr/bin/env bash
# Writes requirements.txt and tests/requirements.txt from their requirements.in files.
#   ./lock_requirements.sh             keep the locked versions where they still fit
#   ./lock_requirements.sh --upgrade   move everything to the latest allowed version
#   ./lock_requirements.sh --check     fail if the files are out of date
set -euo pipefail
cd "$(dirname "$0")"

args=(--quiet --generate-hashes --universal --python-version 3.10
  --custom-compile-command ./lock_requirements.sh)
check=false
case "${1:-}" in
  "") ;;
  --upgrade) args+=(--upgrade) ;;
  --check) check=true ;;
  *) echo "unknown option: $1" >&2; exit 2 ;;
esac

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp requirements.txt "$tmp/app.txt"
cp tests/requirements.txt "$tmp/tests.txt"
uv pip compile requirements.in -o "$tmp/app.txt" "${args[@]}"
uv pip compile tests/requirements.in -c "$tmp/app.txt" -o "$tmp/tests.txt" "${args[@]}"
# uv names the files it read in comments; use their paths in the repo.
sed -i.bak "s|$tmp/app.txt|requirements.txt|" "$tmp/tests.txt"

if $check; then
  diff -u requirements.txt "$tmp/app.txt" && diff -u tests/requirements.txt "$tmp/tests.txt" \
    || { echo "out of date: run enforcer/lock_requirements.sh" >&2; exit 1; }
else
  cp "$tmp/app.txt" requirements.txt
  cp "$tmp/tests.txt" tests/requirements.txt
fi
