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
  if [ "${GITHUB_RUN_ATTEMPT:-1}" = 1 ]; then
    echo "::error::could not upload $archive; if it already exists, use a new version" >&2; exit 1
  fi
  # A re-run after a failed index update: index the archive that is already there.
  gcloud storage cp "$BUCKET/$archive" "$tmp/package/$archive"
fi

# Other charts share this index. Write it only if nobody changed it since it was read.
for attempt in 1 2 3 4 5; do
  generation=$(gcloud storage objects describe "$BUCKET/index.yaml" --format='value(generation)')
  gcloud storage cp "$BUCKET/index.yaml#$generation" "$tmp/index.yaml"
  helm repo index --merge "$tmp/index.yaml" --url "$URL" "$tmp/package"
  if gcloud storage cp --if-generation-match="$generation" --cache-control=max-age=0 \
      "$tmp/package/index.yaml" "$BUCKET/index.yaml"; then
    echo "Published $archive"
    exit 0
  fi
  echo "index.yaml was not updated (attempt $attempt), reading it again"
  sleep $((attempt * 2))
done
echo "::error::could not update index.yaml" >&2
exit 1
