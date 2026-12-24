import 'package:flutter/material.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/responsive.dart';
import '../../core/theme.dart';
import '../../widgets/area_photo.dart';
import '../../widgets/charts.dart';
import '../../widgets/common.dart';
import '../onboarding/onboarding_screens.dart' show locations;

final _overviewProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<Map<String, dynamic>>('/market/overview'));
final _areasProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/areas'));
final _reportsProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/market/reports'));
final _reportProvider = FutureProvider.autoDispose.family<Map<String, dynamic>, String>(
    (ref, id) => ref.watch(apiProvider).get<Map<String, dynamic>>('/market/reports/$id'));

/// Screen 22 – Dubai market intelligence.
class MarketScreen extends ConsumerWidget {
  const MarketScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ov = ref.watch(_overviewProvider);
    final areas = ref.watch(_areasProvider);
    final reports = ref.watch(_reportsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Market intelligence')),
      body: RefreshIndicator(
        onRefresh: () async {
          ref.invalidate(_overviewProvider);
          ref.invalidate(_areasProvider);
          ref.invalidate(_reportsProvider);
        },
        child: ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
          AsyncView(ov, onRetry: () => ref.invalidate(_overviewProvider), data: (m) {
            return Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                TileGrid(
                  columns: context.screenWidth >= 900 ? 4 : 2,
                  children: [
                    MetricTile(label: 'Avg. price / sq ft', value: aed(m['average_price_per_sqft']['value'])),
                    MetricTile(label: 'Avg. gross yield', value: pct(m['average_gross_yield_pct']['value'])),
                    MetricTile(label: '12m price movement', value: pct(m['price_movement_12m_pct']['value'], signed: true)),
                    MetricTile(label: 'Monthly transactions', value: '${toNum(m['monthly_transactions']['value'])?.round() ?? '—'}'),
                  ],
                ),
                const SizedBox(height: Sp.sm),
                Text('Coverage: ${m['geographic_scope']}. Methodology: simple averages across covered areas.',
                    style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
                SourceFootnote(m['sources'] as List),
              ]),
            );
          }),
          SectionHeader('Area-wise analysis', subtitle: 'Latest price per sq ft and gross yield',
              action: 'Compare areas', onAction: () => context.push('/market/compare')),
          AsyncView(areas, onRetry: () => ref.invalidate(_areasProvider), data: (list) {
            final sorted = [...list]..sort((a, b) =>
                (toNum(b['avg_price_sqft']?['value']) ?? 0).compareTo(toNum(a['avg_price_sqft']?['value']) ?? 0));
            final maxV = sorted.isEmpty ? 1 : (toNum(sorted.first['avg_price_sqft']?['value']) ?? 1);
            return Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Card(
                child: Column(children: [
                  for (final a in sorted)
                    InkWell(
                      onTap: () => context.push('/area/${a['slug']}'),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(horizontal: Sp.lg, vertical: Sp.md),
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Row(children: [
                            SizedBox(
                              width: 44,
                              height: 44,
                              child: AreaPhoto(url: a['image_url'] as String?, name: a['name'] as String, radius: 8, iconSize: 20),
                            ),
                            const SizedBox(width: Sp.md),
                            Expanded(child: Text(a['name'], style: context.text.titleSmall)),
                            Text(aed(a['avg_price_sqft']?['value']), style: context.text.labelLarge),
                            const SizedBox(width: Sp.md),
                            SizedBox(
                              width: 56,
                              child: Text(pct(a['gross_yield_pct']?['value']),
                                  textAlign: TextAlign.right, style: context.text.labelLarge!.copyWith(color: context.aq.positive)),
                            ),
                          ]),
                          const SizedBox(height: 6),
                          ClipRRect(
                            borderRadius: BorderRadius.circular(3),
                            child: LinearProgressIndicator(
                              value: (toNum(a['avg_price_sqft']?['value']) ?? 0) / maxV,
                              minHeight: 5,
                              backgroundColor: context.aq.line,
                              color: context.aq.accent,
                            ),
                          ),
                        ]),
                      ),
                    ),
                ]),
              ),
            );
          }),
          const SectionHeader('Market reports', subtitle: 'With data period, source and methodology'),
          AsyncView(reports, onRetry: () => ref.invalidate(_reportsProvider), data: (list) {
            if (list.isEmpty) {
              return const EmptyState(icon: Icons.article_outlined, title: 'No reports published yet');
            }
            return Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Column(children: [
                for (final r in list)
                  Card(
                    margin: const EdgeInsets.only(bottom: Sp.sm),
                    child: ListTile(
                      contentPadding: const EdgeInsets.symmetric(horizontal: Sp.lg, vertical: Sp.sm),
                      title: Text(r['title'], style: context.text.titleSmall),
                      subtitle: Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(r['summary'], maxLines: 2, overflow: TextOverflow.ellipsis),
                          const SizedBox(height: 4),
                          Wrap(spacing: 6, children: [
                            Pill('${shortDate(r['period_start'])} – ${shortDate(r['period_end'])}'),
                            if (r['source']?['is_demo'] == true) const DemoBadge(),
                          ]),
                        ]),
                      ),
                      onTap: () => context.push('/reports/${r['id']}'),
                    ),
                  ),
              ]),
            );
          }),
          const Disclaimer(text: 'Historical market data with sources. No forecast is implied.'),
        ]),
      ),
    );
  }
}

class ReportScreen extends ConsumerWidget {
  const ReportScreen({super.key, required this.id});
  final String id;
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final r = ref.watch(_reportProvider(id));
    return Scaffold(
      appBar: AppBar(title: const Text('Report')),
      body: AsyncView(r, data: (d) => ListView(padding: const EdgeInsets.all(Sp.lg), children: [
            Text(d['title'], style: context.text.headlineSmall),
            const SizedBox(height: Sp.md),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(Sp.lg),
                child: Column(children: [
                  KeyValueRow('Data period', '${shortDate(d['period_start'])} – ${shortDate(d['period_end'])}'),
                  KeyValueRow('Coverage', d['geographic_coverage']),
                  KeyValueRow('Published', shortDate(d['published_at'])),
                  KeyValueRow('Source', d['source']['name']),
                ]),
              ),
            ),
            const SizedBox(height: Sp.lg),
            MarkdownBody(data: d['body']),
            const SizedBox(height: Sp.lg),
            Text('Methodology', style: context.text.titleSmall),
            Text(d['methodology'], style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
            SourceFootnote([d['source']]),
          ])),
    );
  }
}

/// Screen 23 – Area comparison (Pro).
class AreaCompareScreen extends ConsumerStatefulWidget {
  const AreaCompareScreen({super.key});
  @override
  ConsumerState<AreaCompareScreen> createState() => _AreaCompareScreenState();
}

class _AreaCompareScreenState extends ConsumerState<AreaCompareScreen> {
  final Set<String> _sel = {'dubai-marina', 'downtown-dubai', 'business-bay', 'dubai-hills-estate'};
  Future<Map<String, dynamic>>? _future;
  static const _colors = [AqColors.royal, AqColors.emerald, AqColors.gold, AqColors.red];

  void _run() {
    if (_sel.length < 2) return;
    setState(() => _future = ref.read(apiProvider).get<Map<String, dynamic>>('/market/compare-areas', query: {'areas': _sel.toList()}));
  }

  @override
  void initState() {
    super.initState();
    _run();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Compare areas')),
        body: ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
            child: Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
              for (final (slug, name) in locations)
                FilterChip(
                  label: Text(name),
                  selected: _sel.contains(slug),
                  onSelected: (s) {
                    if (s && _sel.length >= 4) {
                      showMessage(context, 'Compare up to 4 areas', error: true);
                      return;
                    }
                    setState(() => s ? _sel.add(slug) : _sel.remove(slug));
                    _run();
                  },
                ),
            ]),
          ),
          if (_sel.length < 2)
            const EmptyState(icon: Icons.compare_arrows_rounded, title: 'Select at least two areas')
          else
            FutureBuilder(
              future: _future,
              builder: (context, snap) {
                if (snap.hasError) return ErrorState(snap.error!, onRetry: _run);
                if (!snap.hasData) return const LoadingList(height: 200, count: 2);
                final areas = snap.data!['areas'] as List;
                Widget chart(String title, String key) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      SectionHeader(title),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
                        child: Card(
                          child: Padding(
                            padding: const EdgeInsets.fromLTRB(Sp.sm, Sp.lg, Sp.lg, Sp.md),
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              TrendChart(series: [
                                for (var i = 0; i < areas.length; i++)
                                  SeriesData(areas[i]['name'], SeriesData.fromApi(areas[i][key]), _colors[i % 4]),
                              ]),
                              const SizedBox(height: Sp.sm),
                              Padding(
                                padding: const EdgeInsets.only(left: Sp.sm),
                                child: Legend([for (var i = 0; i < areas.length; i++) (areas[i]['name'] as String, _colors[i % 4])]),
                              ),
                            ]),
                          ),
                        ),
                      ),
                    ]);
                return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  chart('Price per sq ft', 'price_series'),
                  chart('Average annual rent', 'rent_series'),
                  chart('Transaction activity', 'transactions_series'),
                  chart('New supply (units)', 'supply_series'),
                  const SectionHeader('Yield and risks'),
                  for (final a in areas)
                    Padding(
                      padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.sm),
                      child: Card(
                        child: Padding(
                          padding: const EdgeInsets.all(Sp.lg),
                          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            Text(a['name'], style: context.text.titleMedium),
                            KeyValueRow('Gross yield (est.)', pct(a['indicators']['gross_yield_pct']?['value'])),
                            KeyValueRow('12m price change', pct(a['price_change_12m']?['change_pct'], signed: true)),
                            KeyValueRow('12m rent change', pct(a['rent_change_12m']?['change_pct'], signed: true)),
                            for (final r in a['risks'])
                              Padding(
                                padding: const EdgeInsets.only(top: 4),
                                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                  Icon(Icons.warning_amber_rounded, size: 16, color: context.aq.negative),
                                  const SizedBox(width: 6),
                                  Expanded(child: Text(r, style: context.text.bodySmall)),
                                ]),
                              ),
                          ]),
                        ),
                      ),
                    ),
                  Disclaimer(text: snap.data!['note']),
                ]);
              },
            ),
        ]),
      );
}
