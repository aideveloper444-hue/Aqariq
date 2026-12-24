import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/settings.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';

final _comparisonProvider = FutureProvider.autoDispose.family<Map<String, dynamic>, String>((ref, idsKey) =>
    ref.watch(apiProvider).post<Map<String, dynamic>>('/compare', {'property_ids': idsKey.split(',')}));
final _savedComparisonsProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/comparisons'));

class CompareScreen extends ConsumerWidget {
  const CompareScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final sel = ref.watch(compareProvider);
    final ids = sel.map((p) => p['id'] as String).toList();
    return Scaffold(
      appBar: AppBar(
        title: const Text('Compare'),
        actions: [
          if (sel.isNotEmpty) TextButton(onPressed: () => ref.read(compareProvider.notifier).clear(), child: const Text('Clear')),
        ],
      ),
      body: ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          child: Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
            for (final p in sel)
              InputChip(
                label: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 180), child: Text(p['title'], overflow: TextOverflow.ellipsis)),
                onDeleted: () => ref.read(compareProvider.notifier).toggle(p),
              ),
            if (sel.length < CompareSelection.max)
              ActionChip(
                avatar: const Icon(Icons.add_rounded, size: 18),
                label: Text('Add property (${sel.length}/${CompareSelection.max})'),
                onPressed: () => context.go('/explore'),
              ),
          ]),
        ),
        if (ids.length < 2)
          const EmptyState(
            icon: Icons.compare_arrows_rounded,
            title: 'Select at least two properties',
            message: 'Tap the compare icon on any property to add it here. You can compare up to four.',
          )
        else
          _ComparisonView(ids: ids),
        const _SavedComparisons(),
      ]),
    );
  }
}

class _ComparisonView extends ConsumerWidget {
  const _ComparisonView({required this.ids});
  final List<String> ids;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final key = ids.join(',');
    final v = ref.watch(_comparisonProvider(key));
    return AsyncView(v, onRetry: () => ref.invalidate(_comparisonProvider(key)), data: (d) {
      final props = (d['properties'] as List).cast<Map<String, dynamic>>();
      final hl = (d['highlights'] as Map?) ?? {};
      final limitations = (d['limitations'] as List).cast<String>();
      final rows = <(String, String Function(Map<String, dynamic>), String?)>[
        ('Location', (p) => p['location'], null),
        ('Developer', (p) => p['developer'] ?? '—', null),
        ('Type', (p) => '${titleCase(p['property_type'])} · ${beds(p['bedrooms'])}', null),
        ('Status', (p) => p['completion_status'] == 'ready' ? 'Ready' : 'Off-plan', null),
        ('Price', (p) => aed(p['price']), null),
        ('Size', (p) => sqft(p['size_sqft']), null),
        ('Price / sq ft', (p) => aed(p['price_per_sqft']), 'lowest_price_per_sqft'),
        ('Annual rent', (p) => p['annual_rent'] == null ? 'No data' : '${aed(p['annual_rent'])}\n(${p['rent_basis']})', null),
        ('Gross yield', (p) => pct(p['gross_yield_pct']), 'highest_gross_yield'),
        ('Net yield', (p) => pct(p['net_yield_pct']), 'highest_net_yield'),
        ('Total acquisition cost', (p) => aed(p['total_acquisition_cost']), null),
        ('Monthly cash flow', (p) => aed(p['monthly_cash_flow']), 'highest_monthly_cash_flow'),
        ('Investment score', (p) => p['investment_score']?.toString() ?? 'N/A', 'highest_investment_score'),
        ('Risk level', (p) => titleCase(p['risk_level']), null),
        ('Data confidence', (p) => titleCase(p['data_confidence']), null),
        ('Verification', (p) => titleCase(p['verification_status']), null),
      ];
      final t = context.aq;
      const colW = 150.0, labelW = 132.0;
      return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (limitations.isNotEmpty)
          Padding(
            padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.lg, Sp.lg, 0),
            child: Card(
              color: t.premium.withValues(alpha: .08),
              child: Padding(
                padding: const EdgeInsets.all(Sp.lg),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Icon(Icons.info_outline_rounded, size: 18, color: t.premium),
                    const SizedBox(width: 6),
                    Text('Comparability notes', style: context.text.titleSmall),
                  ]),
                  const SizedBox(height: Sp.sm),
                  for (final l in limitations) Padding(padding: const EdgeInsets.only(bottom: 4), child: Text('• $l', style: context.text.bodySmall)),
                  if (d['ranking_appropriate'] != true)
                    Text('Highlights are hidden because the properties are not directly comparable.',
                        style: context.text.bodySmall!.copyWith(fontWeight: FontWeight.w600)),
                ]),
              ),
            ),
          ),
        const SizedBox(height: Sp.lg),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          child: Card(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                const SizedBox(width: labelW),
                for (final p in props)
                  InkWell(
                    onTap: () => context.push('/property/${p['id']}'),
                    child: Container(
                      width: colW,
                      padding: const EdgeInsets.all(Sp.md),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(p['title'], maxLines: 2, overflow: TextOverflow.ellipsis, style: context.text.titleSmall),
                        if (p['is_demo_data'] == true) const Padding(padding: EdgeInsets.only(top: 4), child: DemoBadge()),
                      ]),
                    ),
                  ),
              ]),
              const Divider(),
              for (var i = 0; i < rows.length; i++)
                Container(
                  color: i.isEven ? t.surfaceAlt.withValues(alpha: .5) : null,
                  child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    SizedBox(
                      width: labelW,
                      child: Padding(
                        padding: const EdgeInsets.all(Sp.md),
                        child: Text(rows[i].$1, style: context.text.labelMedium!.copyWith(color: t.textMuted)),
                      ),
                    ),
                    for (final p in props)
                      SizedBox(
                        width: colW,
                        child: Padding(
                          padding: const EdgeInsets.all(Sp.md),
                          child: Row(children: [
                            Flexible(
                              child: Text(rows[i].$2(p),
                                  style: context.text.bodySmall!.copyWith(
                                    fontWeight: rows[i].$3 != null && hl[rows[i].$3] == p['id'] ? FontWeight.w700 : null,
                                    color: rows[i].$3 != null && hl[rows[i].$3] == p['id'] ? t.positive : null,
                                  )),
                            ),
                            if (rows[i].$3 != null && hl[rows[i].$3] == p['id'])
                              Padding(padding: const EdgeInsets.only(left: 4), child: Icon(Icons.star_rounded, size: 14, color: t.positive)),
                          ]),
                        ),
                      ),
                  ]),
                ),
            ]),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.sm, Sp.lg, 0),
          child: Text('Standard assumptions applied to every property: ${(d['assumptions'] as Map).entries.map((e) => '${titleCase(e.key)} ${e.value}').join('; ')}.',
              style: context.text.bodySmall!.copyWith(color: t.textMuted)),
        ),
        Padding(padding: const EdgeInsets.symmetric(horizontal: Sp.lg), child: SourceFootnote(d['sources'] as List)),
        Padding(
          padding: const EdgeInsets.all(Sp.lg),
          child: Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
            FilledButton.icon(
              icon: const Icon(Icons.auto_awesome_rounded, size: 18),
              label: const Text('Ask AI to explain'),
              onPressed: () => context.go(Uri(path: '/ai', queryParameters: {
                'q': 'Compare these ${props.length} properties and explain the key differences and limitations: '
                    '${props.map((p) => '${p['title']} (id ${p['id']})').join('; ')}',
              }).toString()),
            ),
            OutlinedButton.icon(
              icon: const Icon(Icons.bookmark_add_outlined, size: 18),
              label: const Text('Save'),
              onPressed: () => _save(context, ref, ids),
            ),
            OutlinedButton.icon(
              icon: const Icon(Icons.ios_share_rounded, size: 18),
              label: const Text('Export CSV'),
              onPressed: () => _export(context, ref, ids),
            ),
          ]),
        ),
      ]);
    });
  }

  Future<String?> _save(BuildContext context, WidgetRef ref, List<String> ids, {String? name}) async {
    final n = name ?? 'Comparison ${shortDate(DateTime.now().toIso8601String())}';
    final r = await runAction(context, () => ref.read(apiProvider).post<Map<String, dynamic>>('/comparisons', {'name': n, 'property_ids': ids}),
        success: name == null ? 'Comparison saved' : null);
    ref.invalidate(_savedComparisonsProvider);
    return r?['id'] as String?;
  }

  Future<void> _export(BuildContext context, WidgetRef ref, List<String> ids) async {
    final id = await _save(context, ref, ids, name: 'Export ${shortDate(DateTime.now().toIso8601String())}');
    if (id == null || !context.mounted) return;
    final csv = await runAction(context, () => ref.read(apiProvider).get<String>('/comparisons/$id/export'));
    if (csv == null || !context.mounted) return;
    await Clipboard.setData(ClipboardData(text: csv));
    if (context.mounted) showMessage(context, 'Comparison copied as CSV — paste into any spreadsheet');
  }
}

class _SavedComparisons extends ConsumerWidget {
  const _SavedComparisons();
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = ref.watch(_savedComparisonsProvider);
    final list = v.value ?? const [];
    if (list.isEmpty) return const SizedBox.shrink();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const SectionHeader('Saved comparisons'),
      for (final c in list)
        Padding(
          padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.sm),
          child: Card(
            child: ListTile(
              leading: const Icon(Icons.compare_arrows_rounded),
              title: Text(c['name']),
              subtitle: Text('${(c['property_ids'] as List).length} properties · ${shortDate(c['updated_at'])}'),
              trailing: IconButton(
                tooltip: 'Delete',
                icon: const Icon(Icons.delete_outline_rounded),
                onPressed: () async {
                  await runAction(context, () => ref.read(apiProvider).delete('/comparisons/${c['id']}'));
                  ref.invalidate(_savedComparisonsProvider);
                },
              ),
              onTap: () {
                final sel = ref.read(compareProvider.notifier);
                sel.clear();
                for (final id in (c['property_ids'] as List)) {
                  sel.toggle({'id': id, 'title': 'Saved property'});
                }
              },
            ),
          ),
        ),
    ]);
  }
}
