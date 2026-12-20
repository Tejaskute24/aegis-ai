#!/usr/bin/env bash
# Mint short-lived Supabase JWTs for staging verification.
# MUST be sourced so variables export into the current shell:
#   source backend/scripts/mint_test_tokens.sh
#
# Required env vars:
#   SUPABASE_URL, SUPABASE_ANON_KEY,
#   COMMANDER_EMAIL, COMMANDER_PASSWORD,
#   VIEWER_EMAIL, VIEWER_PASSWORD

set -euo pipefail

for var in SUPABASE_URL SUPABASE_ANON_KEY COMMANDER_EMAIL COMMANDER_PASSWORD VIEWER_EMAIL VIEWER_PASSWORD; do
  if [ -z "${!var:-}" ]; then
    echo "ERROR: Missing required env var: $var" >&2
    return 1 2>/dev/null || exit 1
  fi
done

_mint_token() {
  local email="$1"
  local password="$2"
  local payload
  payload=$(printf '{"email":"%s","password":"%s"}' "$email" "$password")
  curl -fsS -X POST "${SUPABASE_URL%/}/auth/v1/token?grant_type=password" \
    -H "apikey: ${SUPABASE_ANON_KEY}" \
    -H "Content-Type: application/json" \
    -d "$payload" | jq -er '.access_token'
}

export COMMANDER_TOKEN
COMMANDER_TOKEN="$(_mint_token "$COMMANDER_EMAIL" "$COMMANDER_PASSWORD")"
export VIEWER_TOKEN
VIEWER_TOKEN="$(_mint_token "$VIEWER_EMAIL" "$VIEWER_PASSWORD")"

unset -f _mint_token
echo "Exported COMMANDER_TOKEN and VIEWER_TOKEN (expires in 1h; values hidden)."
