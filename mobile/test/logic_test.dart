import 'package:aqariq/core/format.dart';
import 'package:aqariq/core/settings.dart';
import 'package:aqariq/features/auth/auth_screens.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  group('format', () {
    test('aed formats with thousands separators and handles strings/null', () {
      expect(aed(1234567), 'AED 1,234,567');
      expect(aed('1500000.00'), 'AED 1,500,000');
      expect(aed(null), '—');
      expect(aed(2500000, compact: true), 'AED 2.50M');
      expect(aed(750000, compact: true), 'AED 750K');
    });
    test('pct', () {
      expect(pct('7.00'), '7.00%');
      expect(pct(3.456, signed: true), '+3.46%');
      expect(pct(-1.2, signed: true), '-1.20%');
      expect(pct(null), '—');
    });
    test('beds and titleCase', () {
      expect(beds(0), 'Studio');
      expect(beds(2), '2 bed');
      expect(titleCase('off_plan'), 'Off Plan');
    });
  });

  group('validators', () {
    test('email', () {
      expect(validateEmail('a@b.co'), isNull);
      expect(validateEmail('bad'), isNotNull);
      expect(validateEmail(''), isNotNull);
    });
    test('password policy mirrors backend', () {
      expect(validatePassword('Str0ng!Passw0rd'), isNull);
      expect(validatePassword('short1!A'), isNotNull);
      expect(validatePassword('alllowercaseletters'), isNotNull);
    });
  });

  group('compare selection', () {
    late ProviderContainer c;
    setUp(() async {
      SharedPreferences.setMockInitialValues({});
      final prefs = await SharedPreferences.getInstance();
      c = ProviderContainer(overrides: [prefsProvider.overrideWithValue(prefs)]);
    });
    tearDown(() => c.dispose());

    test('enforces the four-property limit and toggles off', () {
      final n = c.read(compareProvider.notifier);
      for (var i = 0; i < 4; i++) {
        expect(n.toggle({'id': '$i', 'title': 'P$i'}), isTrue);
      }
      expect(n.toggle({'id': '5', 'title': 'P5'}), isFalse);
      expect(c.read(compareProvider).length, 4);
      n.toggle({'id': '0', 'title': 'P0'});
      expect(c.read(compareProvider).map((p) => p['id']), ['1', '2', '3']);
    });

    test('selection persists across restarts', () async {
      c.read(compareProvider.notifier).toggle({'id': 'x', 'title': 'X'});
      final prefs = await SharedPreferences.getInstance();
      final c2 = ProviderContainer(overrides: [prefsProvider.overrideWithValue(prefs)]);
      expect(c2.read(compareProvider).single['id'], 'x');
      c2.dispose();
    });
  });
}
