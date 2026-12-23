#!/bin/bash
# Daily update, the steps of ROUTINE.md, run by launchd on Pablo's Mac at 19:30 (com.raised-europe.daily).
# Fetch new funding articles from every source, let Claude read the queue to pipeline/EXTRACT.md (scripts/extract.sh, which stops
# at the weekly usage cap and leaves the rest queued for the next run), check, build, commit and push to main.
# Usage: scripts/daily.sh [--no-push]
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
mkdir -p work
exec >>work/daily.log 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S')"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$HOME/.local/bin"
PUSH=1; [ "${1:-}" = "--no-push" ] && PUSH=0

if [ "$PUSH" = 1 ]; then
  git pull -q --rebase origin main || { echo "git pull failed"; exit 1; }
fi
# one call a day to the directory API, so it clears its expired logs even on a day with no visitors
curl -s -o /dev/null -A site-check --max-time 20 https://enzbrjqdxurrwdpoezxr.supabase.co/functions/v1/raised-startups || echo "directory API did not answer"
out=$(python3 -I pipeline/fetch_new.py) || { echo "fetch failed: $out"; exit 1; }
echo "$out"

q=$(python3 -I pipeline/batch.py count)
if [ "$q" = 0 ]; then echo "nothing queued"; exit 0; fi
scripts/extract.sh 2 20

python3 -I build.py --geo 200 | tail -5 || { echo "build failed"; exit 1; }
# business angels: only the investor names not classified yet are asked about (pipeline/investor_kinds.py); rebuild if any were
kout=$(python3 -I pipeline/investor_kinds.py 2>&1); echo "$kout" | tail -3
kn=$(echo "$kout" | tail -1 | sed -n 's/^new \([0-9][0-9]*\)$/\1/p')
# where a company is based, read from its own website, for new rounds whose article gives no city (pipeline/hq.py); rebuild if any
hout=$(python3 -I pipeline/hq.py 40 2>&1); echo "$hout" | tail -2
hn=$(echo "$hout" | tail -1 | sed -n 's/^new \([0-9][0-9]*\)$/\1/p')
if { [ -n "$kn" ] && [ "$kn" != 0 ]; } || { [ -n "$hn" ] && [ "$hn" != 0 ]; }; then python3 -I build.py --geo 40 | tail -3 || { echo "build failed"; exit 1; }; fi
# the last look before it goes online: the built site is opened in a headless browser (scripts/smoke.py). If it does not pass, what
# is online stays, today's work waits in git stash and the tree is left clean, so tomorrow's run starts from the last good day
if ! python3 scripts/smoke.py; then
  git stash push -q -u -m "daily $(date +%Y-%m-%d), not published" -- data docs
  echo "NOT PUBLISHED: the built site did not pass (its files: git stash list)"; exit 1
fi
git add data docs
if git diff --cached --quiet; then echo "nothing to commit"; exit 0; fi
git -c core.hooksPath=/dev/null commit -q -m "Daily update ($(date +%Y-%m-%d)): $(python3 -I -c "import json;print(len(json.load(open('docs/rounds.json'))['rounds']))") rounds, $(python3 -I pipeline/batch.py count) articles still queued"
[ "$PUSH" = 1 ] && { git push -q origin main && echo "pushed $(git rev-parse --short HEAD)" && sleep 120 && python3 -I scripts/indexnow.py; }
exit 0
