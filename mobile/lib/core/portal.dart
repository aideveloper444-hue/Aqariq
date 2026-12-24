/// Hand-off between the investor app and the admin/partner portal, which are served from the same
/// origin (the portal under /admin). On web the session moves through sessionStorage of the same tab,
/// so tokens never appear in a URL. On mobile there is no portal to hand off to.
library;

export 'portal_stub.dart' if (dart.library.js_interop) 'portal_web.dart';

/// Where the admin & partner portal lives, relative to this app's origin (or an absolute URL).
const adminPortalUrl = String.fromEnvironment('ADMIN_PORTAL_URL', defaultValue: '/admin');

/// Roles that use the admin/partner portal instead of the investor app.
bool isPortalRole(String role) => role.isNotEmpty && role != 'user';
