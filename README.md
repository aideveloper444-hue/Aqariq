# Aqariq EstateAI

AI-powered real estate investment research platform for Dubai: property discovery, area intelligence,
a deterministic investment calculator, portfolio tracking, and a grounded AI analyst. It also includes a web admin and
broker/developer portal.

**Invest Smarter. Grow Wealthier.**

| Part | Path | Stack |
|---|---|---|
| API | [`backend/`](backend/) | Python 3.11, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL (SQLite for tests), Anthropic SDK |
| Mobile + web app | [`mobile/`](mobile/) | Flutter 3 (Android, iOS, web), Riverpod, go_router, fl_chart, flutter_map |
| Admin & partner portal | [`admin/`](admin/) | Next.js 16, React 19, TypeScript, Tailwind 4 |
| Docs | [`docs/`](docs/) | OpenAPI spec, security review, AI design, production checklist |

> **Important: the bundled dataset is synthetic.** `python -m app.seed --demo` loads fictional developers, projects and
> listings with randomised market figures, attributed to a data source of kind `demo`. Every screen labels it
> "Demo data". Real launch requires licensed data. See [docs/PRODUCTION_CHECKLIST.md](docs/PRODUCTION_CHECKLIST.md).

---

## Quick start (local development)

### 1. API

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                                # set AQARIQ_SECRET_KEY; optionally AQARIQ_ANTHROPIC_API_KEY
python -m alembic upgrade head
python -m app.seed --demo                           # plans + synthetic demo data (dev only)
python -m app.seed --admin you@yourcompany.com      # prints a one-time generated password
uvicorn app.main:app --reload
```

- Interactive API docs: http://localhost:8000/docs (disabled in production)
- In development, OTP codes are written to the API log (`DEV OTP for …`) instead of being emailed.
- Without `AQARIQ_ANTHROPIC_API_KEY` everything works except the AI analyst, which returns a clear "AI not configured" error.

#### Real data instead of the demo dataset

```bash
python -m app.reference_data --purge-demo --areas     # remove demo rows; load real area profiles + photos
python -m app.import_dld --transactions Transactions.csv --rents Rent_Contracts.csv --dry-run   # check
python -m app.import_dld --transactions Transactions.csv --rents Rent_Contracts.csv --until 2026-10   # write (skip partial month)
```

Download the CSVs from the Dubai Land Department open-data page (https://dubailand.gov.ae/en/open-data/real-estate-data/).
Listings come from verified brokers/developers via the partner portal. Until then, `python -m app.seed --demo-listings` adds 64 fictional listings (labelled "Demo data", generic CC0 photos) on the real areas without touching market data; `--purge-demo` removes them. Area photo licences: `backend/static/CREDITS.md`.
Set `AQARIQ_PUBLIC_BASE_URL` to the API's public origin so photo URLs are correct, then re-run `--areas`.

### 2. Admin & partner portal

```bash
cd admin
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 npm run dev     # http://localhost:3000
```

Sign in with the admin account created above. To use **one link for everyone**, build the Flutter web app and run `python tool/serve_web.py` in `mobile/`, then open http://localhost:8080: admins, brokers and developers are sent to `/admin` after signing in, investors stay in the app. See [docs/DEPLOYMENT_SINGLE_ORIGIN.md](docs/DEPLOYMENT_SINGLE_ORIGIN.md). Broker/developer users see only the partner portal. Link them to an
organisation under **Users** (super admin only).

### 3. Mobile app

```bash
cd mobile
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1   # Android emulator → host machine
# iOS simulator / web: API_BASE_URL=http://localhost:8000/api/v1 (add the web origin to AQARIQ_CORS_ORIGINS)
```

Release builds are HTTPS-only. Always pass the production API URL:

```bash
flutter build apk --release --dart-define=API_BASE_URL=https://api.example.com/api/v1 \
  --dart-define=MAP_TILE_URL=https://<licensed-tile-provider>/{z}/{x}/{y}.png
flutter build ipa --release --dart-define=API_BASE_URL=https://api.example.com/api/v1
```

Android release signing reads `mobile/android/key.properties` (not committed). See the comment in
`mobile/android/app/build.gradle.kts`.

### 4. Everything in Docker

```bash
# .env next to docker-compose.yml: POSTGRES_PASSWORD, AQARIQ_SECRET_KEY, optional AQARIQ_ANTHROPIC_API_KEY
docker compose up --build
```

Starts PostgreSQL + PostGIS, Redis (shared rate limits), the API (runs migrations on start) and the admin portal.

---

## Verification

| Check | Command | Result at handover |
|---|---|---|
| Backend tests | `cd backend && pytest` | 63 passed |
| Lint | `ruff check app tests` | clean |
| Static security scan | `bandit -r app -c pyproject.toml` | no issues |
| Dependency CVEs (Python) | `pip-audit -r requirements.txt` | no known vulnerabilities |
| Flutter analyzer / tests | `flutter analyze && flutter test` | no issues, 7 passed |
| Admin type-check / lint / build | `npx tsc --noEmit && npm run lint && npm run build` | clean |
| Dependency CVEs (npm) | `npm audit --omit=dev` | 0 vulnerabilities |

The financial engine tests use hand-computed expected values (`backend/tests/test_finance.py`), as the acceptance
criteria require independent test cases.

---

## Architecture

```
Flutter app ─┐                     ┌─ PostgreSQL (+PostGIS)
Admin web  ──┼─ HTTPS ─ FastAPI ───┼─ Redis (rate limits)
Partner web ─┘     │               └─ SMTP (OTP email)
                   └─ AI layer ─── Anthropic API (Claude Opus 5.5)
                        │
                        └─ read-only tools → DB queries, scoring engine, finance engine
```

- **Financial engine** (`backend/app/services/finance.py`): `Decimal` arithmetic, documented formulas, scenarios.
  The AI never computes figures. It calls this engine as a tool.
- **Scoring engine** (`services/scoring.py`): transparent weighted rules; components without data are excluded,
  not guessed; demo data caps confidence.
- **AI analyst** (`services/ai/`): tool-use loop over 8 read-only tools. Every answer stores the sources and
  property IDs the tools actually touched; the app renders them under the answer. See [docs/AI.md](docs/AI.md).
- **Entitlements** (`services/entitlements.py`): plan limits are enforced server-side; prices and limits are edited in
  the admin portal.
- **RBAC** (`core/permissions.py`): 7 admin roles plus broker/developer, each with an explicit permission set; every
  admin write is audit-logged.

Screen-to-code map for the 33 mobile screens in the brief: [docs/SCREENS.md](docs/SCREENS.md).

---

## Regulatory scope (first release)

Built as a **research and analytics platform**. It does not implement fractional ownership, fund collection,
tokenisation, custody, securities, investment execution, or brokerage/advisory services. Broker contact only
forwards an enquiry after explicit, logged consent to a verified licensed partner.
