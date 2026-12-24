import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api.dart';
import '../../core/auth.dart';
import '../../widgets/common.dart';

/// Set of "type:id" keys the user has saved. Server-backed, so it survives restarts and devices.
class SavedIds extends AsyncNotifier<Set<String>> {
  @override
  Future<Set<String>> build() async {
    final auth = ref.watch(authProvider);
    if (auth.status != AuthStatus.signedIn) return {};
    final rows = await ref.read(apiProvider).get<List>('/watchlist/ids');
    return {for (final r in rows) '${r['item_type']}:${r['item_id']}'};
  }

  Future<void> toggle(BuildContext context, String type, String id) async {
    final key = '$type:$id';
    final current = {...?state.value};
    final wasSaved = current.contains(key);
    // optimistic update
    state = AsyncData(wasSaved ? (current..remove(key)) : (current..add(key)));
    final api = ref.read(apiProvider);
    final ok = await runAction(
      context,
      () async {
        wasSaved ? await api.delete('/watchlist/$type/$id') : await api.post('/watchlist', {'item_type': type, 'item_id': id});
        return true;
      },
      success: wasSaved ? 'Removed from watchlist' : 'Saved to watchlist',
    );
    if (ok == null && context.mounted) {
      ref.invalidateSelf(); // roll back to server truth
    }
    ref.invalidate(watchlistProvider);
  }
}

final savedIdsProvider = AsyncNotifierProvider<SavedIds, Set<String>>(SavedIds.new);

final watchlistProvider = FutureProvider.autoDispose<Map<String, dynamic>>(
  (ref) => ref.watch(apiProvider).get<Map<String, dynamic>>('/watchlist'),
);
