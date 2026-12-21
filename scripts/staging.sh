#!/bin/zsh
# Builds and deploys raised-staging: a copy of the directory API for the checks, so no test ever writes to the real one.
# The same code with STAGING = true: its own schema (raised_staging), test origins on this machine, and every email kept
# in raised_staging.mails instead of sent (the checks read it with GET ?mails=<an @example.com address>).
#   scripts/staging.sh          build and deploy
#   scripts/staging.sh --build  only build supabase/functions/raised-staging/index.ts (not committed: it is generated)
set -euo pipefail
cd "$(dirname "$0")/.."
src=supabase/functions/raised-startups/index.ts
out=supabase/functions/raised-staging
mkdir -p "$out"
perl -pe 's/\braised\.(meta|listings|investors|requests|outbox|hits|logos|mails)\b/raised_staging.$1/g; s/\b(schema(?: if not exists)?) raised\b/$1 raised_staging/g; s/^const STAGING = false;/const STAGING = true;/' "$src" > "$out/index.ts"
# the copy must be what it says: test mode on, no table of the real schema left
grep -q '^const STAGING = true;' "$out/index.ts" || { echo "staging flag not set"; exit 1; }
if grep -nE '\braised\.(meta|listings|investors|requests|outbox|hits|logos|mails)\b|schema (if not exists )?raised\b' "$out/index.ts"; then echo "a reference to the real schema is left"; exit 1; fi
echo "built $out/index.ts"
[[ "${1:-}" == "--build" ]] && exit 0
supabase functions deploy raised-staging --project-ref enzbrjqdxurrwdpoezxr
