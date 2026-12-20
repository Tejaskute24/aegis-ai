# Aegis-AI Operational Runbooks

## 1. Deploy Rollback
1. Open your Render service (`aegis-ai`) → **Events / Deploys**, select the last healthy deploy, and click **Rollback / Redeploy**, **or**
2. Run `git revert <bad-sha> && git push origin main` so CI runs and redeploys the reverted commit.
3. Verify `/health` returns `200` with the expected `version` (`RENDER_GIT_COMMIT`) and `/ready` returns `200`.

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
