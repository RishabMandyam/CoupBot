#!/bin/sh
# Publish a clean, standalone build without switching branches or staging
# anything in the developer's working tree. Never rewrite published history.
set -eu
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain -- coupbot models web)" ]; then
  echo "Commit the game and browser build sources before publishing." >&2
  exit 1
fi
python3 web/build.py
branch=refs/heads/gh-pages
parent=
if [ -n "$(git ls-remote --heads origin "$branch")" ]; then
  git fetch origin "$branch"
  parent=$(git rev-parse FETCH_HEAD)
fi
rev=$(git rev-parse --short HEAD)
export GIT_DIR="$(git rev-parse --absolute-git-dir)"
export GIT_WORK_TREE="$PWD/runs/site"
scratch=$(mktemp -d "$PWD/runs/publish.XXXXXXXX")
trap 'rm -f "$scratch/index" && rmdir "$scratch"' EXIT
export GIT_INDEX_FILE="$scratch/index"
cd "$GIT_WORK_TREE"
git read-tree --empty
git add --force -- .
tree=$(git write-tree)
if [ -n "$parent" ]; then
  if [ "$(git rev-parse "$parent^{tree}")" = "$tree" ]; then
    echo "Already published."
    exit 0
  fi
  set -- -p "$parent"
else
  set --
fi
commit=$(git commit-tree "$tree" "$@" -m "Publish the solo game from $rev")
git push origin "$commit:$branch"
