#!/usr/bin/env bash
# Push the live checkout to the cloud host. Run on jellyfin, from the checkout, after the merge and the build.
#
#   scripts/push-cloud.sh            # code, app, data, audio; restarts only when Python moved
#   scripts/push-cloud.sh --env      # also (re)writes the host's .env: OPENROUTER_API_KEY and the home link
#   scripts/push-cloud.sh --dry-run  # shows what would move
#
# The v2 store (data/v2/trane.sqlite) stays home: the push takes a snapshot and copies it to the host as the
# off-site copy, and copies the v2 bundle (data/build-v2/).
#
# The host owns three files and the push never touches them: data/overrides.json (Edit mode),
# data/users.sqlite (the login), data/trace.json (heard). Pull the edits first: scripts/pull-cloud.sh.
set -euo pipefail
HOST=${TRANE_CLOUD:-trane@trane.marco-ferri.me}
MUSIC=${TRANE_MUSIC:-/mnt/media1/Music}
cd "$(dirname "$0")/.."

DRY=() ; ENV=0
for a in "$@"; do
  case $a in
    --dry-run) DRY=(--dry-run) ;;
    --env) ENV=1 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done
[ -f app/dist/browser/index.html ] || { echo "no app build: cd app && npm ci && npm run build" >&2; exit 1; }
[ -f data/build/manifest.json ] || { echo "no content bundle: uv run python -m trane.build" >&2; exit 1; }
RS=(rsync -az --copy-dirlinks --info=stats1 "${DRY[@]}")
t0=$(date +%s)

# 1. Code, content and the built app. -R keeps the paths; --delete drops what left them.
moved=$("${RS[@]}" -R --delete --itemize-changes --exclude __pycache__ \
  trane/ content/ app/dist/ deploy/ pyproject.toml uv.lock .python-version "$HOST:app/" | tee /dev/stderr | grep -E '^([<>ch]|\*deleting).* (trane/|pyproject\.toml|uv\.lock|\.python-version)' || true)

# 2. Data the server reads. The evidence stems (Opus, PNG) stay home: the server reads only the JSON.
"${RS[@]}" -R --delete data/build/ data/analysis/ "$HOST:app/"
# The v2 bundle (trane.v2.build), when there is one. The v2 store stays home; its newest snapshot goes over as the
# off-site copy, and the host keeps the newest 14 (trane-a90).
if [ -f data/build-v2/manifest.json ]; then
  "${RS[@]}" -R --delete data/build-v2/ "$HOST:app/"
fi
if [ -f data/v2/trane.sqlite ] && [ ${#DRY[@]} = 0 ]; then
  snap=$(uv run --frozen python -m trane.v2.store backup)
  ssh "$HOST" 'mkdir -p app/data/v2/backups'
  "${RS[@]}" "$snap" "$HOST:app/data/v2/backups/"
  ssh "$HOST" 'cd app/data/v2/backups && ls -1 trane-*.sqlite | head -n -14 | xargs -r rm --'
fi
"${RS[@]}" -R data/covers/ data/sources/ data/ask/index.sqlite "$HOST:app/"
"${RS[@]}" -R --delete --include='*/' --include='*.json' --exclude='*' --prune-empty-dirs data/evidence/ "$HOST:app/"

# 3. The shelf (every folder name at home) and the audio: the tracks that legacy annotates, and every track of the
#    v2 bundle (trane-a97: the record page of the new version plays every track of a record).
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
ls -1 "$MUSIC" > "$tmp/shelf.txt"
"${RS[@]}" "$tmp/shelf.txt" "$HOST:app/data/shelf.txt"
uv run --frozen python - "$tmp/files.txt" <<'PY'
import sys, yaml, glob, json, os
out = []
for f in sorted(glob.glob("content/albums/*.yaml")):
    a = yaml.safe_load(open(f))
    out += [f"{a['dir']}/{t['file']}" for t in a.get("tracks", [])]
legacy = len(out)
if os.path.isfile("data/build-v2/audio.json"):
    out += sorted(set(json.load(open("data/build-v2/audio.json"))["tracks"].values()) - set(out))
open(sys.argv[1], "w").write("\n".join(out) + "\n")
print(f"{len(out)} tracks ({legacy} of legacy, {len(out) - legacy} more of the new version)", file=sys.stderr)
PY
"${RS[@]}" --files-from="$tmp/files.txt" "$MUSIC/" "$HOST:music/"

# 4. Secrets, mode 600: the Ask key, and the home link (trane-a95): the shared token and the Funnel URL of the home
#    process, which the home .env holds as TRANE_HOME_PUBLIC_URL. Never the Jellyfin key: the host never calls Jellyfin.
if [ $ENV = 1 ] && [ ${#DRY[@]} = 0 ]; then
  { grep -E '^(OPENROUTER_API_KEY|TRANE_HOME_TOKEN)=' .env
    sed -n 's/^TRANE_HOME_PUBLIC_URL=/TRANE_HOME_URL=/p' .env
    echo TRANE_SOURCE=cloud; } | ssh "$HOST" 'umask 077; cat > app/.env'
  ENV_WRITTEN=1
  echo "host .env written (OPENROUTER_API_KEY, TRANE_HOME_TOKEN, TRANE_HOME_URL, TRANE_SOURCE)"
fi

# 5. Python moved, or a new .env → sync the venv and restart. Content and app changes need no restart.
if [ ${#DRY[@]} = 0 ]; then
  if [ -n "$moved" ] || [ "${ENV_WRITTEN:-0}" = 1 ] || ! ssh "$HOST" 'sudo systemctl is-active trane' >/dev/null 2>&1; then
    ssh "$HOST" 'cd app && uv sync --frozen --no-dev -q && sudo systemctl restart trane && sleep 3 && sudo systemctl is-active trane'
  fi
fi
echo "pushed in $(( $(date +%s) - t0 )) s"
