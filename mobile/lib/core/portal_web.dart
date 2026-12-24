import 'dart:convert';
import 'dart:js_interop';

extension type _Storage(JSObject _) implements JSObject {
  external String? getItem(String key);
  external void setItem(String key, String value);
  external void removeItem(String key);
}

extension type _Location(JSObject _) implements JSObject {
  external void assign(String url);
}

@JS('sessionStorage')
external _Storage get _session;

@JS('location')
external _Location get _location;

// Keys shared with admin/src/lib/api.ts.
const _portalTokensKey = 'aq_tokens';
const _handoffKey = 'aq_handoff';

bool get portalHandoffSupported => true;

bool openAdminPortal(String url, String accessToken, String refreshToken) {
  try {
    _session.setItem(_portalTokensKey, jsonEncode({'access_token': accessToken, 'refresh_token': refreshToken}));
    _location.assign(url);
    return true;
  } catch (_) {
    return false; // storage blocked: stay in the investor app
  }
}

({String access, String refresh})? takePortalHandoff() {
  try {
    final raw = _session.getItem(_handoffKey);
    if (raw == null) return null;
    _session.removeItem(_handoffKey);
    final m = jsonDecode(raw) as Map<String, dynamic>;
    final a = m['access_token'], r = m['refresh_token'];
    return a is String && r is String ? (access: a, refresh: r) : null;
  } catch (_) {
    return null;
  }
}
