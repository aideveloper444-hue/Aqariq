# One link for investors, admins and partners

Everyone opens the same site and signs in on the same page. The API reports the account's role and the app
sends the person to the right place:

| Role | After sign-in |
|---|---|
| `user` (investor) | Investor app at `/` |
| `broker`, `developer`, and every admin role | Admin & partner portal at `/admin` |

A regular user who signs in on `/admin` directly is sent to `/`. Signing out of the portal returns to the shared
sign-in page (`/#/signin`).

## How the session moves

Both apps are served from **one origin**. The session is handed over through the browser tab's `sessionStorage`,
so tokens never appear in a URL:

- App to portal: the Flutter web app writes `aq_tokens` (the portal's own key) and navigates to `/admin`.
  It forgets the session locally without revoking it ([mobile/lib/core/portal_web.dart](../mobile/lib/core/portal_web.dart)).
- Portal to app: the portal writes `aq_handoff`, clears its own session and navigates to `/`. The app reads the
  key once at start-up and deletes it ([admin/src/lib/api.ts](../admin/src/lib/api.ts)).

This only works on the same origin (scheme, host and port). On the native mobile apps there is no portal, so
staff accounts simply use the investor app.

## Routing

| Path | Served by |
|---|---|
| `/admin`, `/admin/*` | Next.js admin portal (built with `basePath: "/admin"`; `NEXT_PUBLIC_BASE_PATH` changes it) |
| everything else | Flutter web build (`mobile/build/web`) |
| API | Separate origin, e.g. `https://api.example.com` (add the site origin to `AQARIQ_CORS_ORIGINS`) |

**Local development:** `python tool/serve_web.py` (from `mobile/`) serves the Flutter build on port 8080 and
forwards `/admin` to the portal's dev server on port 3000. Open http://localhost:8080.

**Production (nginx example):**

```nginx
server {
    listen 443 ssl;
    server_name app.example.com;

    location /admin {
        proxy_pass http://admin:3000;          # Next.js standalone server
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # main.dart.js is ~4 MB raw, ~1.2 MB compressed: always compress the app bundle.
    gzip on;
    gzip_types application/javascript application/json application/wasm text/css font/otf;
    gzip_min_length 1024;

    location / {
        root /srv/aqariq-web;                  # contents of mobile/build/web
        try_files $uri $uri/ /index.html;
        add_header Cache-Control "no-cache";  # index.html and the bootstrap must always revalidate
    }

    # The bootstrap requests main.dart.js?v=<build hash>, so a given URL never changes: cache it for a year.
    location = /main.dart.js {
        root /srv/aqariq-web;
        add_header Cache-Control "public, max-age=31536000, immutable";
    }
}
```

Build settings:

- Flutter: `flutter build web --release --dart-define=API_BASE_URL=https://api.example.com/api/v1`
  (optional `--dart-define=ADMIN_PORTAL_URL=/admin`).
- Admin: `NEXT_PUBLIC_API_URL=https://api.example.com/api/v1`, optional `NEXT_PUBLIC_BASE_PATH=/admin` and
  `NEXT_PUBLIC_USER_APP_URL=/`.
- API: `AQARIQ_CORS_ORIGINS=["https://app.example.com"]`.

The role checks in the apps only decide where to send people. Access is enforced by the API, which checks every
admin and partner request against the account's role.
