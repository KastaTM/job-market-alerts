#!/usr/bin/env bash
# Restore data/jobs.db from the state branch (default: job-state), if it exists.
set -euo pipefail
STATE_BRANCH="${STATE_BRANCH:-job-state}"
DB_PATH="${DB_PATH:-data/jobs.db}"

if git ls-remote --exit-code --heads origin "$STATE_BRANCH" >/dev/null 2>&1; then
  git fetch --no-tags --depth=1 origin "$STATE_BRANCH"
  mkdir -p "$(dirname "$DB_PATH")"
  git show FETCH_HEAD:jobs.db > "$DB_PATH"
  echo "State restored from '$STATE_BRANCH' ($(wc -c < "$DB_PATH") bytes)"
else
  echo "No '$STATE_BRANCH' branch yet: companies will be bootstrapped on this run"
fi
