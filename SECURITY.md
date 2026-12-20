# Security Policy

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities.

Instead, use GitHub **Security → Advisories → Report a vulnerability** on this repository (or contact the repository maintainers directly).

Please include:
- A clear description of the issue and affected endpoint/file.
- Steps to reproduce or a minimal proof of concept.
- Potential impact.

## Key Security Principles
- Secrets are never committed; any leaked key must be rotated **first** before rewriting history.
- Plans are always saved `pending` / `approved=false` with human-in-the-loop approval and no auto-execution path.
- Severity and verification are computed deterministically in Python (`app/services/severity.py`, `app/services/verification.py`).
