import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/property_card.dart';
import '../onboarding/onboarding_screens.dart' show locations;
import 'watchlist_controller.dart';

/// Screen 24 – Watchlist.
class WatchlistScreen extends ConsumerWidget {
  const WatchlistScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = ref.watch(watchlistProvider);
    const tabs = [('property', 'Properties'), ('area', 'Locations'), ('project', 'Projects'), ('developer', 'Developers'), ('comparison', 'Comparisons')];
    return DefaultTabController(
      length: tabs.length,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Watchlist'),
          bottom: TabBar(isScrollable: true, tabAlignment: TabAlignment.start, tabs: [for (final t in tabs) Tab(text: t.$2)]),
        ),
        body: AsyncView(v, onRetry: () => ref.invalidate(watchlistProvider), data: (d) {
          return TabBarView(children: [
            for (final (key, label) in tabs)
              Builder(builder: (context) {
                final items = (d[key] as List?) ?? [];
                if (items.isEmpty) {
                  return EmptyState(
                    icon: Icons.bookmark_border_rounded,
                    title: 'No saved ${label.toLowerCase()}',
                    message: 'Tap the bookmark icon to save items here.',
                    action: key == 'property' ? 'Explore properties' : null,
                    onAction: key == 'property' ? () => context.go('/explore') : null,
                  );
                }
                return ListView.separated(
                  padding: const EdgeInsets.all(Sp.lg),
                  itemCount: items.length,
                  separatorBuilder: (_, _) => const SizedBox(height: Sp.sm),
                  itemBuilder: (_, i) {
                    final it = items[i] as Map<String, dynamic>;
                    if (key == 'property') return PropertyListTile(it, trailing: SaveButton(propertyId: it['id']));
                    return Card(
                      child: ListTile(
                        title: Text(it['name'] ?? ''),
                        subtitle: Text('Saved ${shortDate(it['saved_at'])}'),
                        trailing: IconButton(
                          tooltip: 'Remove',
                          icon: const Icon(Icons.bookmark_remove_outlined),
                          onPressed: () => ref.read(savedIdsProvider.notifier).toggle(context, key, it['id']),
                        ),
                        onTap: key == 'area' ? () => context.push('/area/${it['slug']}') : (key == 'comparison' ? () => context.go('/compare') : null),
                      ),
                    );
                  },
                );
              }),
          ]);
        }),
      ),
    );
  }
}

final _notificationsProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<Map<String, dynamic>>('/notifications'));

class NotificationsScreen extends ConsumerWidget {
  const NotificationsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = ref.watch(_notificationsProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          IconButton(tooltip: 'Alert settings', icon: const Icon(Icons.tune_rounded), onPressed: () => context.push('/alerts')),
          TextButton(
            onPressed: () async {
              await runAction(context, () => ref.read(apiProvider).post('/notifications/read-all'));
              ref.invalidate(_notificationsProvider);
            },
            child: const Text('Mark all read'),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(_notificationsProvider.future),
        child: AsyncView(v, onRetry: () => ref.invalidate(_notificationsProvider), data: (d) {
          final items = (d['items'] as List).cast<Map<String, dynamic>>();
          if (items.isEmpty) {
            return ListView(children: [
              EmptyState(icon: Icons.notifications_none_rounded, title: 'You\'re all caught up',
                  message: 'Set up alerts to hear about verified price changes and new matches.',
                  action: 'Manage alerts', onAction: () => context.push('/alerts')),
            ]);
          }
          return ListView.separated(
            itemCount: items.length,
            separatorBuilder: (_, _) => const Divider(),
            itemBuilder: (_, i) {
              final n = items[i];
              return ListTile(
                tileColor: n['read'] == true ? null : context.aq.accent.withValues(alpha: .05),
                leading: Icon(switch (n['kind']) {
                  'price_change' => Icons.sell_outlined,
                  'new_match' => Icons.home_work_outlined,
                  'developer_announcement' => Icons.campaign_outlined,
                  'support' => Icons.support_agent_rounded,
                  _ => Icons.notifications_outlined,
                }),
                title: Text(n['title'], style: context.text.titleSmall),
                subtitle: Text('${n['body']}\n${shortDate(n['created_at'])}'),
                isThreeLine: true,
                onTap: () async {
                  if (n['read'] != true) {
                    ref.read(apiProvider).post('/notifications/${n['id']}/read').ignore();
                  }
                  final pid = (n['data'] as Map?)?['property_id'];
                  if (pid != null) await context.push('/property/$pid');
                  ref.invalidate(_notificationsProvider);
                },
              );
            },
          );
        }),
      ),
    );
  }
}

final _alertsProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/alerts'));

const _alertLabels = {
  'price_change': 'Verified property price changes',
  'new_match': 'New matching properties',
  'project_status': 'Project status updates',
  'developer_announcement': 'Developer announcements',
  'rental_market': 'Rental market changes',
  'area_report': 'Area market reports',
};

/// Screen 25 – Alerts.
class AlertsScreen extends ConsumerWidget {
  const AlertsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = ref.watch(_alertsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Alerts')),
      floatingActionButton: FloatingActionButton.extended(
        icon: const Icon(Icons.add_alert_outlined),
        label: const Text('New alert'),
        onPressed: () async {
          final created = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, builder: (_) => const _NewAlertSheet());
          if (created == true) ref.invalidate(_alertsProvider);
        },
      ),
      body: AsyncView(v, onRetry: () => ref.invalidate(_alertsProvider), data: (list) {
        if (list.isEmpty) {
          return const EmptyState(icon: Icons.notifications_active_outlined, title: 'No alerts yet',
              message: 'Alerts are only sent for verified events, and never twice for the same event.');
        }
        return ListView(padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, 96), children: [
          for (final a in list)
            Card(
              margin: const EdgeInsets.only(bottom: Sp.sm),
              child: SwitchListTile(
                title: Text(_alertLabels[a['alert_type']] ?? titleCase(a['alert_type'])),
                subtitle: Text(_describe(a['criteria'] as Map)),
                value: a['is_active'] as bool,
                onChanged: (on) async {
                  await runAction(context, () => ref.read(apiProvider).patch('/alerts/${a['id']}', {'is_active': on}));
                  ref.invalidate(_alertsProvider);
                },
                secondary: IconButton(
                  tooltip: 'Delete',
                  icon: const Icon(Icons.delete_outline_rounded),
                  onPressed: () async {
                    await runAction(context, () => ref.read(apiProvider).delete('/alerts/${a['id']}'));
                    ref.invalidate(_alertsProvider);
                  },
                ),
              ),
            ),
        ]);
      }),
    );
  }

  static String _describe(Map c) {
    final parts = <String>[
      if (c['area_slugs'] != null) (c['area_slugs'] as List).map((s) => titleCase(s.toString().replaceAll('-', ' '))).join(', '),
      if (c['max_price'] != null) 'up to ${aed(c['max_price'], compact: true)}',
      if (c['bedrooms'] != null) beds(c['bedrooms']),
      if (c['min_change_pct'] != null) 'changes ≥ ${c['min_change_pct']}%',
    ];
    return parts.isEmpty ? 'All' : parts.join(' · ');
  }
}

class _NewAlertSheet extends ConsumerStatefulWidget {
  const _NewAlertSheet();
  @override
  ConsumerState<_NewAlertSheet> createState() => _NewAlertSheetState();
}

class _NewAlertSheetState extends ConsumerState<_NewAlertSheet> {
  String _type = 'new_match';
  final Set<String> _areas = {};
  final _maxPrice = TextEditingController();
  int? _beds;

  @override
  void dispose() {
    _maxPrice.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
        padding: EdgeInsets.fromLTRB(Sp.xl, 0, Sp.xl, Sp.xl + MediaQuery.viewInsetsOf(context).bottom),
        child: SingleChildScrollView(
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: [
            Text('New alert', style: context.text.titleLarge),
            const SizedBox(height: Sp.md),
            DropdownButtonFormField<String>(
              initialValue: _type,
              decoration: const InputDecoration(labelText: 'Alert type'),
              items: [for (final e in _alertLabels.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
              onChanged: (v) => setState(() => _type = v!),
            ),
            const SizedBox(height: Sp.md),
            Text('Areas (optional)', style: context.text.labelLarge),
            const SizedBox(height: Sp.sm),
            Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
              for (final (slug, name) in locations)
                FilterChip(label: Text(name), selected: _areas.contains(slug),
                    onSelected: (s) => setState(() => s ? _areas.add(slug) : _areas.remove(slug))),
            ]),
            if (_type == 'new_match') ...[
              const SizedBox(height: Sp.md),
              TextField(controller: _maxPrice, keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Maximum price (optional)', suffixText: 'AED')),
              const SizedBox(height: Sp.md),
              Wrap(spacing: Sp.sm, children: [
                for (final b in [0, 1, 2, 3, 4])
                  ChoiceChip(label: Text(beds(b)), selected: _beds == b, onSelected: (s) => setState(() => _beds = s ? b : null)),
              ]),
            ],
            const SizedBox(height: Sp.xl),
            FilledButton(
              onPressed: () async {
                final ok = await runAction(context, () => ref.read(apiProvider).post('/alerts', {
                      'alert_type': _type,
                      'criteria': {
                        if (_areas.isNotEmpty) 'area_slugs': _areas.toList(),
                        if (num.tryParse(_maxPrice.text) != null) 'max_price': num.parse(_maxPrice.text),
                        'bedrooms': ?_beds,
                      },
                    }));
                if (ok != null && context.mounted) Navigator.pop(context, true);
              },
              child: const Text('Create alert'),
            ),
          ]),
        ),
      );
}
