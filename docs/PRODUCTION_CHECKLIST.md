# Production launch checklist

Items that need business decisions, contracts or credentials. The code is ready for them, but they cannot be completed from this repository.

## Data & licensing (blocking)
- [ ] Sign data licences (listing inventory providers, market data, rental evidence) that permit commercial display and AI use.
      Do not assume Dubai Land Department or other official sources allow unrestricted API access or redistribution.
- [ ] Create a `DataSource` per licence in Admin → Data sources, with licence notes and methodology.
- [ ] Load real data (area-metric CSV import, partner inventory, or a provider integration job) and **do not run `--demo`**.
- [ ] Licensed property photography: the app shows a branded placeholder until listing image URLs are supplied.
- [ ] Map tiles: replace the OpenStreetMap default (`MAP_TILE_URL`) with a commercially licensed provider.

## Partners
- [ ] Verify broker licences and developer registrations before setting them to `verified`.
- [ ] Create partner user accounts and link them to their organisation (Admin → Users, super admin).

## Infrastructure
- [ ] PostgreSQL 16 (managed), automated backups and point-in-time recovery; Redis for rate limits.
- [ ] Environment: `AQARIQ_ENV=production`, strong `AQARIQ_SECRET_KEY` (48+ random chars, from a secrets manager),
      `AQARIQ_DATABASE_URL`, `AQARIQ_CORS_ORIGINS` (admin + web app origins), `AQARIQ_TRUSTED_HOSTS`,
      `AQARIQ_RATE_LIMIT_STORAGE=redis://…`, `FORWARDED_ALLOW_IPS=<load balancer CIDR>`.
- [ ] TLS everywhere (load balancer / CDN). Admin portal behind an IP allow-list or SSO is recommended.
- [ ] Error tracking and APM (Sentry / Datadog / CloudWatch) and log retention policy.
- [ ] Scheduled jobs: account-deletion purge (30 days), expired OTP/refresh-token cleanup, data refresh imports.

## Email / SMS
- [ ] `AQARIQ_OTP_DELIVERY=smtp` with a transactional email provider (SPF/DKIM/DMARC configured). SMS OTP needs an SMS provider adapter.

## Payments (blocking for paid plans)
- [ ] Choose a UAE-licensed payment provider and implement its adapter: a hosted checkout plus a signed webhook that creates the
      `Subscription`/`Payment` rows. Then set `AQARIQ_PAYMENT_PROVIDER` accordingly; `sandbox` is refused in production.
- [ ] App-store billing: Apple/Google require in-app purchase for digital subscriptions sold inside mobile apps. Decide on
      IAP versus web-only purchase before store submission.
- [ ] VAT registration and tax-compliant receipts.

## AI
- [ ] `AQARIQ_ANTHROPIC_API_KEY` from a production workspace with spend limits.
- [ ] Build and run the evaluation set (docs/AI.md) and review flagged answers weekly.

## Mobile release
- [ ] Android: upload keystore + `android/key.properties`; Play Console listing, data-safety form, privacy policy URL.
- [ ] iOS: bundle ID, signing team, App Store Connect listing, privacy nutrition labels (requires macOS/Xcode to build).
- [ ] Push notifications: add Firebase Cloud Messaging (`firebase_messaging`) and a device-token table. In-app notifications
      are implemented; push delivery is not.
- [ ] Bundle Inter/Manrope TTFs in `assets/google_fonts/` and set `allowRuntimeFetching = false` for offline-first fonts.

## Legal / regulatory (blocking)
- [ ] Review against UAE PDPL (privacy), RERA/DLD advertising rules (permit numbers on listings), consumer protection, and
      financial-promotion rules for the AI analysis wording.
- [ ] Publish Terms, Privacy Policy and AI disclaimer; link them from sign-up (currently a placeholder tap target).
- [ ] Independent penetration test and security sign-off.
