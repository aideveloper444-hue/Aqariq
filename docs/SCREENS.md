# Screen map

Where each screen from the design brief lives. Paths are relative to `mobile/lib/features/` unless noted.

| # | Screen | Implementation | API |
|---|---|---|---|
| 1 | Splash | `onboarding/onboarding_screens.dart` · `SplashScreen` | — |
| 2 | Welcome | `onboarding/…` · `WelcomeScreen` | — |
| 3–6 | Country, objective, budget, locations | `onboarding/…` · `OnboardingFlow` | saved via `PUT /me/preferences` after verification |
| 7 | Account creation + OTP | `auth/auth_screens.dart` · `SignUpScreen`, `VerifyEmailScreen` | `/auth/register`, `/auth/verify-email` |
| 8 | Permissions explainer | `onboarding/…` · `PermissionsScreen` | — |
| 9 | Home dashboard | `home/home_screen.dart` | `GET /home`, `/areas/{slug}` |
| 10 | Explore + filters + sort | `explore/explore_screen.dart` · `ExploreScreen`, `FilterSheet` | `GET /properties` |
| 11 | Map discovery (synced with list) | `explore/…` · `ExploreMap` | `GET /properties?bbox=` |
| 12 | Area intelligence | `area/area_screen.dart` | `GET /areas/{slug}` |
| 13 | Property detail | `property/property_screens.dart` · `PropertyDetailScreen` | `GET /properties/{id}` |
| 14 | AI assistant | `ai/ai_screen.dart` | `/ai/chat`, `/ai/sessions` |
| 15 | AI property analysis | `property/…` · `PropertyAnalysisScreen` (+ AI narrative via chat) | `GET /properties/{id}/analysis` |
| 16 | AI comparison | Compare → "Ask AI to explain" | `/ai/chat` with `compare_properties` tool |
| 17 | Investment calculator | `calculator/calculator_screen.dart` | `POST /calculator` |
| 18 | Compare properties | `compare/compare_screen.dart` | `POST /compare`, `/comparisons` |
| 19 | Portfolio dashboard | `portfolio/portfolio_screens.dart` · `PortfolioScreen` | `GET /portfolios` |
| 20 | Add property | `portfolio/…` · `AddHoldingScreen` | `POST /portfolios/{id}/holdings` |
| 21 | Property performance | `portfolio/…` · `HoldingPerformanceScreen` | `GET /portfolios/holdings/{id}/performance` |
| 22 | Market intelligence | `market/market_screen.dart` · `MarketScreen`, `ReportScreen` | `/market/overview`, `/market/reports` |
| 23 | Area comparison | `market/…` · `AreaCompareScreen` (Pro) | `/market/compare-areas` |
| 24 | Watchlist | `watchlist/watchlist_screens.dart` · `WatchlistScreen` | `/watchlist` |
| 25 | Alerts & notifications | `watchlist/…` · `AlertsScreen`, `NotificationsScreen` | `/alerts`, `/notifications` |
| 26 | Broker contact (consent) | `property/…` · `ContactAgentSheet` | `/properties/{id}/contact-options`, `POST /leads` |
| 27 | Partner dashboard | `admin/` → Partner portal (Inventory, My leads, Analytics) | `/partner/*` |
| 28 | Developer dashboard | `admin/` → Partner portal → Projects & announcements | `/partner/projects`, `/partner/announcements` |
| 29 | Subscription plans | `subscription/subscription_screens.dart` · `PlansScreen` | `/plans`, `/subscription/checkout` |
| 30 | Subscription management | `subscription/…` · `ManageSubscriptionScreen` | `/subscription`, `/cancel`, `/resume` |
| 31 | Profile | `profile/profile_screens.dart` · `ProfileScreen` | `/me`, `/me/preferences` |
| 32 | Settings (theme, notifications, security, privacy, deletion) | `profile/…` · `SettingsScreen` | `/me/consents`, `/auth/change-password`, `/me/delete-request` |
| 33 | Support | `profile/…` · `SupportScreen` | `/support/tickets`, `/support/faqs` |

## Admin dashboard sections (brief §5)

All 20 sections live in `admin/src/views/` and are filtered by role in `registry.tsx`. Overview, users, listing
verification, leads, support, notifications, projects, developers, brokers, areas, data sources and CSV import,
market reports, AI configuration, AI performance, plans, payments and audit logs are separate views. Property and
project management are covered by verification and projects respectively.

## Shared design system

- Tokens (colours, spacing, light/dark): `mobile/lib/core/theme.dart`, `admin/src/app/globals.css`
- Components: `mobile/lib/widgets/` (metric tiles, property cards, badges, source footnotes, charts, empty/error/loading states, upgrade sheet), `admin/src/components/ui.tsx`
- Every data screen has loading (skeleton), empty, error (with retry, offline and upgrade variants) and success states.
