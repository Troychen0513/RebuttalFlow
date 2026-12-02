#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
rev=$(git rev-parse HEAD)
remote=$(git remote get-url --push origin)
main=$(git ls-remote --exit-code "$remote" refs/heads/main)
if [ "${main%%[[:space:]]*}" != "$rev" ] || [ -n "$(git status --porcelain -- .)" ]; then
  echo "Push this revision to main and commit any website changes before deploying." >&2
  exit 1
fi
npm run typecheck
npm run build

# Build the publishing commit in isolation; never switch the source checkout.
site=$(mktemp -d)
trap 'rm -rf "$site"' EXIT
git -C "$site" init -q -b gh-pages
git -C "$site" remote add origin "$remote"
if git ls-remote --exit-code --heads "$remote" refs/heads/gh-pages >/dev/null; then
  git -C "$site" fetch -q --depth=1 origin refs/heads/gh-pages
  git -C "$site" reset --soft FETCH_HEAD
  # The index and worktree start empty; stage only this build below.
else
  rc=$?
  [ "$rc" -eq 2 ] || exit "$rc"
fi
cp -R dist/index.html dist/mark.svg dist/third-party-licenses.txt dist/review-demo.html dist/assets "$site/"
touch "$site/.nojekyll"
git -C "$site" add -A
if git -C "$site" diff --cached --quiet; then
  echo "This build is already published."
  exit 0
fi
git -C "$site" commit -qm "Publish Workflow Studio from $rev"
git -C "$site" push origin HEAD:refs/heads/gh-pages
