# Threat Model

See [SECURITY_CHECKLIST.md](../SECURITY_CHECKLIST.md) for the full T1–T12 threat-to-test matrix.

## Residual Risks & Accepted Trade-offs (MVP)
- **Single-process state:** Rate-limit buckets, WebSocket tickets (`_ws_tickets`), and sensor debounce windows live in memory per worker (`--workers 1`). Multi-worker horizontal scaling requires Redis.
- **No external WAF / DDoS shield:** Protected by Render proxy + per-route streaming caps + rate limits.
- **Action pinning:** GitHub Actions currently use major version tags (`@v4`, `@v1`); upgrade to commit SHAs before regulated production use.
- **Lockfile hashes:** `requirements.txt` should be compiled with `pip-compile --generate-hashes` in a Linux build environment matching the Docker image.
