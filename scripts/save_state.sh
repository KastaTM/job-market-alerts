#!/usr/bin/env bash
# Commit data/jobs.db to the state branch (default: job-state) without touching main.
set -euo pipefail
STATE_BRANCH="${STATE_BRANCH:-job-state}"
DB_PATH="${DB_PATH:-data/jobs.db}"
STATE_DIR="${STATE_DIR:-${RUNNER_TEMP:-/tmp}/job-state-worktree}"
MESSAGE="${STATE_MESSAGE:-state: update $(date -u +%Y-%m-%dT%H:%MZ)}"

[ -f "$DB_PATH" ] || { echo "No database at $DB_PATH, nothing to save"; exit 0; }

git config user.name  >/dev/null || git config user.name  "github-actions[bot]"
git config user.email >/dev/null || git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

rm -rf "$STATE_DIR"
if git ls-remote --exit-code --heads origin "$STATE_BRANCH" >/dev/null 2>&1; then
  git fetch --no-tags --depth=1 origin "$STATE_BRANCH"
  git worktree add --detach "$STATE_DIR" FETCH_HEAD
else
  git worktree add --detach "$STATE_DIR"
  git -C "$STATE_DIR" checkout --quiet --orphan "$STATE_BRANCH"
  git -C "$STATE_DIR" rm -rf --quiet .
fi

cp "$DB_PATH" "$STATE_DIR/jobs.db"
git -C "$STATE_DIR" add jobs.db
if git -C "$STATE_DIR" diff --cached --quiet; then
  echo "State unchanged, nothing to commit"
else
  git -C "$STATE_DIR" commit --quiet -m "$MESSAGE"
  git -C "$STATE_DIR" push --quiet origin "HEAD:refs/heads/$STATE_BRANCH"
  echo "State saved to '$STATE_BRANCH'"
fi
git worktree remove --force "$STATE_DIR"
