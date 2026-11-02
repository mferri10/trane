#!/usr/bin/env bash
# Bring the cloud host's Edit-mode overrides home, so git keeps them. Run on jellyfin, in the live checkout, before
# a merge. The deploy session then commits data/overrides.json on master (deploy_notes, Merge).
#
#   scripts/pull-cloud.sh          # refuses when the local file has uncommitted edits
#   scripts/pull-cloud.sh --force  # takes the host's file anyway
set -euo pipefail
HOST=${TRANE_CLOUD:-trane@trane.marco-ferri.me}
cd "$(dirname "$0")/.."
if [ "${1:-}" != --force ] && ! git diff --quiet -- data/overrides.json 2>/dev/null; then
  echo "data/overrides.json has local edits not in git. Commit them, or pass --force to take the host's file." >&2
  exit 1
fi
if ! ssh "$HOST" 'test -f app/data/overrides.json'; then
  echo "the host has no overrides.json: nothing to pull"
  exit 0
fi
rsync -a "$HOST:app/data/overrides.json" data/overrides.json
git --no-pager diff --stat -- data/overrides.json
echo "pulled. Changed → commit it on master."
