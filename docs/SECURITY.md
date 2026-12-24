# Security review

Scope: `backend/`, `admin/`, `mobile/`, reviewed by hand and with automated tools at handover.

## Automated results

| Tool | Scope | Result |
|---|---|---|
| bandit | backend/app | 0 issues (3 reviewed and marked intentional: dev default secret rejected in production, `"bearer"` token type, `random` for synthetic demo seed only) |
| ruff (incl. flake8-bandit `S` rules) | backend | clean |
| pip-audit | backend/requirements.txt | no known vulnerabilities |
| npm audit | admin (production deps) | 0 vulnerabilities |
| pytest security cases | backend/tests | lockout, token tampering/`alg:none`, refresh reuse, RBAC, IDOR, consent, CSV injection, body limits, prod config guards |

## Controls implemented

**Authentication**
- Passwords: argon2id; policy of 10+ characters with 3 character classes, enforced server-side and mirrored in the app.
- Login: generic error for unknown email or wrong password, timing equalised with a dummy hash; lockout after 5 failures for 15 minutes.
- Email OTP: 6 digits, HMAC-hashed at rest, 10-minute expiry, 5 attempts, single use, earlier codes invalidated on reissue.
- Access JWT (HS256, 15 min, `exp/sub/type` required, algorithm pinned) plus an opaque refresh token (30 days, hashed at rest)
  with **rotation and reuse detection**: replaying a used refresh token revokes the whole token family.
- Password change or reset, role change and deactivation revoke all refresh tokens.
- Registration and forgot-password do not reveal whether an account exists.

**Authorisation**
- Explicit least-privilege permission sets per role (`core/permissions.py`); every admin route declares its permission.
- Role changes and partner-organisation linkage require `roles:assign` (super admin). Found during review: an
  operations admin could previously re-link a broker account to another organisation and read its lead PII. Fixed, with a regression test.
- Object-level checks on every user-owned resource (portfolios, holdings, cash flows, AI sessions, comparisons, alerts, notifications):
  other users get 404, not 403.
- Partners are scoped to their organisation's inventory and leads; any partner edit resets the listing to `pending`.

**Data protection & privacy**
- Lead sharing requires explicit consent captured as an immutable `ConsentRecord` (IP, timestamp, recipient). The
  user sees the recipient and the shared fields first.
- Consent management, data export, and account deletion request (immediate deactivation and session revocation).
- Partners see contact details only while the user's account is active.

**Input & output handling**
- Pydantic validation on every body/query (lengths, ranges, patterns, whitelisted alert criteria and plan-limit keys).
- ORM-only queries. The free-text search strips `%`/`_` wildcards and is parameterised.
- CSV exports neutralise formula injection (`=`, `+`, `-`, `@`).
- CSV import: 2 MB and 20,000-row caps, full validation and dry run before any write.
- Request body limit (1 MB; 3 MB for import). Generic 500 responses, with details only in server logs.

**Transport & headers**
- API: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, restrictive CSP, `Cache-Control: no-store`, HSTS in production.
- Admin: strict CSP (`connect-src` limited to the API origin), frame-deny, HSTS, no `X-Powered-By`, `noindex`.
- CORS: explicit origins, no credentials (bearer tokens), wildcard refused in production.
- Mobile: release builds are HTTPS-only (`usesCleartextTraffic=false`; iOS ATS default), `allowBackup=false`,
  tokens in Keychain/Keystore via `flutter_secure_storage`.

**AI-specific**
- The model has only read-only, input-validated tools with capped result sizes. It has no SQL, file system or network.
- Tool results are framed as data; the system prompt tells the model to ignore instructions inside them (prompt-injection defence
  for partner-supplied descriptions).
- Admin "extra instructions" are appended to, not substituted for, the grounding rules (2,000-character cap).
- Per-user daily quotas (plan-based) plus a per-IP rate limit on `/ai/chat`. Refusals are handled and logged.

**Operational**
- `Settings` refuses to start in staging/production with: the default or short secret, SQLite, wildcard CORS,
  sandbox payments, or console OTP delivery.
- OpenAPI/docs disabled in production. Containers run as non-root users with health checks.
- Audit log for logins, lockouts, registrations, verifications, role and plan changes, leads, imports and broadcasts.

## Known limitations / follow-ups

1. **Rate limiting** uses in-memory storage by default. Set `AQARIQ_RATE_LIMIT_STORAGE=redis://…` (compose does this) when
   running more than one API instance, and set `FORWARDED_ALLOW_IPS` to your load balancer so client IPs are real.
2. **Admin tokens** are kept in `sessionStorage`, mitigated by the strict CSP. For higher assurance, move the admin to a
   backend-for-frontend with HttpOnly cookies, and add TOTP MFA for admin roles (recommended before launch).
3. **Account deletion** deactivates immediately; a scheduled purge job (30 days) still needs to be deployed.
4. **Penetration test** by an independent firm is still required (acceptance criterion 14).
5. `script-src 'unsafe-inline'` is needed by the Next.js runtime; move to nonce-based CSP if the admin becomes server-rendered.
