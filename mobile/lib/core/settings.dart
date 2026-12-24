import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

final prefsProvider = Provider<SharedPreferences>((ref) => throw UnimplementedError('overridden in main'));

class ThemeModeController extends Notifier<ThemeMode> {
  @override
  ThemeMode build() {
    final v = ref.watch(prefsProvider).getString('theme');
    return ThemeMode.values.firstWhere((m) => m.name == v, orElse: () => ThemeMode.light);
  }

  void set(ThemeMode mode) {
    state = mode;
    ref.read(prefsProvider).setString('theme', mode.name);
  }
}

final themeModeProvider = NotifierProvider<ThemeModeController, ThemeMode>(ThemeModeController.new);

/// Properties selected for comparison (max 4). Persisted so the selection survives restarts.
class CompareSelection extends Notifier<List<Map<String, dynamic>>> {
  static const max = 4;

  @override
  List<Map<String, dynamic>> build() {
    final raw = ref.watch(prefsProvider).getString('compare');
    if (raw == null) return [];
    try {
      return (jsonDecode(raw) as List).cast<Map<String, dynamic>>();
    } catch (_) {
      return [];
    }
  }

  bool contains(String id) => state.any((p) => p['id'] == id);

  /// Returns false if the limit was hit.
  bool toggle(Map<String, dynamic> property) {
    final id = property['id'] as String;
    if (contains(id)) {
      _set(state.where((p) => p['id'] != id).toList());
      return true;
    }
    if (state.length >= max) return false;
    _set([...state, {'id': id, 'title': property['title'], 'image': property['image']}]);
    return true;
  }

  void clear() => _set([]);

  void _set(List<Map<String, dynamic>> v) {
    state = v;
    ref.read(prefsProvider).setString('compare', jsonEncode(v));
  }
}

final compareProvider = NotifierProvider<CompareSelection, List<Map<String, dynamic>>>(CompareSelection.new);

class OnboardingSeen extends Notifier<bool> {
  @override
  bool build() => ref.watch(prefsProvider).getBool('onboarded') ?? false;
  void markSeen() {
    state = true;
    ref.read(prefsProvider).setBool('onboarded', true);
  }
}

final onboardingSeenProvider = NotifierProvider<OnboardingSeen, bool>(OnboardingSeen.new);
