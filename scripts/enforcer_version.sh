#!/usr/bin/env bash
# Prints version=X.Y.Z and release=true|false for the krr-enforcer chart.
# release is true when the version differs from the one in commit $1.
set -euo pipefail

chart=helm/krr-enforcer/Chart.yaml
field() { sed -n "s/^$1: *\"\{0,1\}\([^\" ]*\)\"\{0,1\} *$/\1/p"; }

before=${1:?usage: enforcer_version.sh <commit>}
version=$(field version < "$chart")
app_version=$(field appVersion < "$chart")

if ! [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]; then
  echo "::error::'$version' in $chart is not a version like 1.2.3" >&2; exit 1
fi
if [ "$version" != "$app_version" ]; then
  echo "::error::version $version and appVersion $app_version in $chart differ" >&2; exit 1
fi

previous=$(git show "$before:$chart" | field version)
echo "version=$version"
if [ "$version" = "$previous" ]; then echo "release=false"; else echo "release=true"; fi
