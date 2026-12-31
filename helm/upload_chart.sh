#!/usr/bin/env bash
# Publishes the krr-enforcer chart of the checked out commit.
# Run by .github/workflows/enforcer-release.yml.
set -euo pipefail

BUCKET=gs://robusta-charts
URL=https://robusta-charts.storage.googleapis.com
ROOT=$(cd "$(dirname "$0")/.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/chart" "$tmp/package"

# Package the committed files, not the working folder.
git -C "$ROOT" archive HEAD:helm/krr-enforcer | tar -x -C "$tmp/chart"
helm package "$tmp/chart" --destination "$tmp/package"
archive=$(cd "$tmp/package" && ls krr-enforcer-*.tgz)
python3 "$ROOT/scripts/check_package_files.py" --root "$ROOT/helm/krr-enforcer" "$tmp/package/$archive"

# Generation 0 means "only if it does not exist": a published chart is never replaced.
if ! gcloud storage cp --if-generation-match=0 "$tmp/package/$archive" "$BUCKET/$archive"; then
  # On a re-run the same chart may already be there. Use that archive, if its files are the same.
  mkdir "$tmp/ours" "$tmp/theirs"
  tar -xzf "$tmp/package/$archive" -C "$tmp/ours"
  gcloud storage cp "$BUCKET/$archive" "$tmp/package/$archive"
  tar -xzf "$tmp/package/$archive" -C "$tmp/theirs"
  if ! diff -r "$tmp/ours" "$tmp/theirs"; then
    echo "::error::$archive is already published with other content; use a new version" >&2; exit 1
  fi
fi

# Other charts share this index. Write it only if nobody changed it since it was read.
for attempt in 1 2 3 4 5; do
  if generation=$(gcloud storage objects describe "$BUCKET/index.yaml" --format='value(generation)') \
    && gcloud storage cp "$BUCKET/index.yaml#$generation" "$tmp/index.yaml" \
    && helm repo index --merge "$tmp/index.yaml" --url "$URL" "$tmp/package" \
    && gcloud storage cp --if-generation-match="$generation" --cache-control=max-age=0 \
      "$tmp/package/index.yaml" "$BUCKET/index.yaml"; then
    echo "Published $archive"
    exit 0
  fi
  echo "index.yaml was not updated (attempt $attempt)"
  sleep $((attempt * 2))
done
echo "::error::could not update index.yaml" >&2
exit 1
