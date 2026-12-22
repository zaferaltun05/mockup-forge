# Security Policy

## Local-First & Safe Processing Guarantees
- **Loopback Only by Default:** `mockupforge.server` binds to `127.0.0.1` by default and makes zero outbound network requests.
- **Memory & Upload Ceilings:** Requests are capped at 25 MB and decoded images are rejected above 150 megapixels to prevent decompression bombs.
- **Static Path Containment:** Static file serving resolves and verifies all paths stay strictly inside `mockupforge/web/`.
- **Non-Destructive Exports:** Source artwork files are never modified; disk batch exports auto-suffix colliding filenames.

## Reporting a Vulnerability
Report security issues privately via GitHub Security Advisories or directly to the maintainer with reproduction steps.
