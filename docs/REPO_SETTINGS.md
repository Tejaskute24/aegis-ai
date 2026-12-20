# GitHub Repository Settings (Manual Checklist)

Apply at `https://github.com/Tejaskute24/aegis-ai/settings`:

1. **Branch protection on `main`:**
   - Require pull request with at least 1 approving review + CODEOWNERS review.
   - Require status checks: `lint-test`, `db-tests`, `docker-build`, `secrets`, `deps`, `static`, `image-scan`, `no-service-key-in-frontend`.
   - Require linear history; block force pushes and branch deletions.
2. **Environments:**
   - `staging`: secrets `SUPABASE_PROJECT_REF`, `SUPABASE_ACCESS_TOKEN`, `SUPABASE_DB_PASSWORD`, `RENDER_DEPLOY_HOOK_URL`; var `API_BASE_URL`.
   - `production` (when provisioned): required reviewers, tag restriction `v*`, separate Supabase project and Render service, `DEMO_MODE=false`.
3. **Security & analysis:**
   - Enable Dependabot alerts, Dependabot security updates, secret scanning, and push protection.
