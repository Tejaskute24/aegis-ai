# Aegis-AI Operational Runbooks

## 1. Deploy Rollback (by image tag)
1. Identify the last good commit SHA in GitHub Actions or GHCR (`ghcr.io/tejaskute24/aegis-ai/backend:<sha>`).
2. Revert the bad commit on `main` (`git revert <sha> && git push origin main`) or trigger Render manual deploy of the previous commit.
3. Verify `/health` returns `200` with the expected `version` and `/ready` returns `200`.

## 2. Key Rotation
1. Generate a new key in Supabase / LLM / Groq dashboard.
2. Update the secret in Render Environment Variables and GitHub Environment Secrets.
3. Redeploy staging and confirm `/ready` returns `200`.
4. Revoke the old key. On any gitleaks hit: **rotate first**, then clean git history.

## 3. Failed Migration Recovery
1. Migrations are forward-only (`supabase/migrations/2026...sql`).
2. Never edit an already-applied migration.
3. Write a new corrective migration, test with `supabase db reset && supabase test db`, and push to `main`.

## 4. LLM / Embedding Provider Outage
- Outside `DEMO_MODE`, audio/video fallbacks are explicitly non-corroborating (`fallback_used=true`, `hazard_type="other"`).
- Toggle `AUTO_DRAFT_PLANS=false` in Render env vars to pause automatic drafting without a code deploy.
