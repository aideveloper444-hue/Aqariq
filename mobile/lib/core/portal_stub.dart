/// Non-web platforms: no admin portal hand-off.
bool get portalHandoffSupported => false;

/// Opens the admin portal signed in with these tokens. Returns false when unsupported.
bool openAdminPortal(String url, String accessToken, String refreshToken) => false;

/// Tokens handed over by the admin portal (a regular user who signed in there), consumed once.
({String access, String refresh})? takePortalHandoff() => null;
