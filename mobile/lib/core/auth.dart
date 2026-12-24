import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api.dart';
import 'portal.dart';

enum AuthStatus { unknown, signedOut, signedIn }

@immutable
class AuthState {
  const AuthState(this.status, [this.user]);
  final AuthStatus status;
  final Map<String, dynamic>? user;

  String get firstName => (user?['full_name'] as String? ?? '').split(' ').first;
  String get role => user?['role'] as String? ?? 'user';
}

/// Onboarding answers captured before the account exists, saved after verification.
class OnboardingDraft {
  String? country;
  final Set<String> objectives = {};
  double? budgetMin;
  double? budgetMax;
  final Set<String> locations = {};

  Map<String, dynamic> toPreferences() => {
        if (country != null) 'country': country,
        'objectives': objectives.toList(),
        'budget_min': budgetMin,
        'budget_max': budgetMax,
        'locations': locations.toList(),
      };
}

final onboardingDraftProvider = Provider<OnboardingDraft>((ref) => OnboardingDraft());

class AuthController extends Notifier<AuthState> {
  late ApiClient _api;

  @override
  AuthState build() {
    _api = ref.watch(apiProvider);
    sessionExpiredHandler.handler = () {
      if (state.status == AuthStatus.signedIn) state = const AuthState(AuthStatus.signedOut);
    };
    _restore();
    return const AuthState(AuthStatus.unknown);
  }

  Future<void> _restore() async {
    // A regular user who signed in on the admin portal arrives here with their session handed over.
    final handoff = takePortalHandoff();
    if (handoff != null) await _api.tokens.save(handoff.access, handoff.refresh);
    if (await _api.tokens.refresh == null) {
      state = const AuthState(AuthStatus.signedOut);
      return;
    }
    try {
      final me = await _api.get<Map<String, dynamic>>('/auth/me');
      if (await _openPortalFor(me)) return;
      state = AuthState(AuthStatus.signedIn, me);
    } on ApiException catch (e) {
      // Offline at launch: keep the session; screens will show their own offline states.
      state = e.isOffline ? const AuthState(AuthStatus.signedIn, {}) : const AuthState(AuthStatus.signedOut);
    }
  }

  Future<void> _completeSignIn(Map<String, dynamic> tokens) async {
    await _api.tokens.save(tokens['access_token'], tokens['refresh_token']);
    final me = await _api.get<Map<String, dynamic>>('/auth/me');
    if (await _openPortalFor(me)) return;
    state = AuthState(AuthStatus.signedIn, me);
  }

  /// Admin, broker and developer accounts use the admin/partner portal (same site, under /admin).
  /// On web their session moves there and this app forgets it; returns true when leaving the app.
  Future<bool> _openPortalFor(Map<String, dynamic> me) async {
    if (!isPortalRole(me['role'] as String? ?? 'user') || !portalHandoffSupported) return false;
    final access = await _api.tokens.access, refresh = await _api.tokens.refresh;
    if (access == null || refresh == null) return false;
    await _api.tokens.clear(); // the portal now owns this session; don't revoke it
    if (openAdminPortal(adminPortalUrl, access, refresh)) {
      state = const AuthState(AuthStatus.unknown); // splash while the browser navigates
      return true;
    }
    await _api.tokens.save(access, refresh);
    return false;
  }

  Future<void> register({
    required String fullName,
    required String email,
    required String password,
    String? phoneCode,
    String? phone,
    required bool marketing,
  }) async {
    final draft = ref.read(onboardingDraftProvider);
    await _api.post('/auth/register', {
      'full_name': fullName,
      'email': email,
      'password': password,
      if (phone != null && phone.isNotEmpty) 'phone': phone,
      if (phone != null && phone.isNotEmpty) 'phone_country_code': phoneCode,
      if (draft.country != null) 'country': draft.country,
      'accept_terms': true,
      'marketing_opt_in': marketing,
    }, false);
  }

  Future<void> verifyEmail(String email, String code) async {
    final tokens = await _api.post<Map<String, dynamic>>('/auth/verify-email', {'email': email, 'code': code}, false);
    await _api.tokens.save(tokens['access_token'], tokens['refresh_token']);
    final draft = ref.read(onboardingDraftProvider);
    try {
      await _api.put('/me/preferences', draft.toPreferences());
    } on ApiException {
      // Preferences can be edited later in Profile; don't block sign-in.
    }
    await _completeSignIn(tokens);
  }

  Future<void> resendCode(String email) => _api.post('/auth/resend-code', {'email': email}, false);

  Future<void> signIn(String email, String password) async {
    final tokens = await _api.post<Map<String, dynamic>>('/auth/login', {'email': email, 'password': password}, false);
    await _completeSignIn(tokens);
  }

  Future<void> forgotPassword(String email) => _api.post('/auth/forgot-password', {'email': email}, false);

  Future<void> resetPassword(String email, String code, String newPassword) =>
      _api.post('/auth/reset-password', {'email': email, 'code': code, 'new_password': newPassword}, false);

  Future<void> refreshUser() async {
    state = AuthState(AuthStatus.signedIn, await _api.get<Map<String, dynamic>>('/auth/me'));
  }

  Future<void> signOut() async {
    final r = await _api.tokens.refresh;
    if (r != null) {
      try {
        await _api.post('/auth/logout', {'refresh_token': r}, false);
      } on ApiException {
        // best effort
      }
    }
    await _api.tokens.clear();
    state = const AuthState(AuthStatus.signedOut);
  }
}

final authProvider = NotifierProvider<AuthController, AuthState>(AuthController.new);
