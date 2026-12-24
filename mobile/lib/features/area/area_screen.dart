import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/responsive.dart';
import '../../core/theme.dart';
import '../../widgets/area_photo.dart';
import '../../widgets/charts.dart';
import '../../widgets/common.dart';
import '../watchlist/watchlist_controller.dart';

final areaProvider = FutureProvider.autoDispose.family<Map<String, dynamic>, String>(
  (ref, slug) => ref.watch(apiProvider).get<Map<String, dynamic>>('/areas/$slug'),
);

/// Screen 12 – Area intelligence.
class AreaScreen extends ConsumerWidget {
  const AreaScreen({super.key, required this.slug});
  final String slug;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = ref.watch(areaProvider(slug));
    return Scaffold(
      appBar: AppBar(
        title: Text(v.value?['name'] ?? 'Area'),
        actions: [
          if (v.value != null)
            Builder(builder: (context) {
              final saved = ref.watch(savedIdsProvider).value?.contains('area:${v.value!['id']}') ?? false;
              return IconButton(
                tooltip: 'Watch area',
                icon: Icon(saved ? Icons.bookmark_rounded : Icons.bookmark_border_rounded, color: saved ? context.aq.premium : null),
                onPressed: () => ref.read(savedIdsProvider.notifier).toggle(context, 'area', v.value!['id']),
              );
            }),
        ],
      ),
      body: AsyncView(v, onRetry: () => ref.invalidate(areaProvider(slug)), data: (a) {
        final ind = a['indicators'] as Map<String, dynamic>;
        final series = a['series'] as Map<String, dynamic>;
        final pc = a['price_change_12m'];
        final rc = a['rent_change_12m'];
        final sources = {
          for (final m in ind.values.whereType<Map>())
            if (m['source'] != null) m['source']['source_id']: m['source'],
        }.values.toList();
        final imageUrl = a['image_url'] as String?;
        return ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.md),
            child: LayoutBuilder(builder: (context, c) => SizedBox(
              height: (c.maxWidth * 9 / 16).clamp(0, 380).toDouble(),
              child: AreaPhoto(url: imageUrl, name: a['name'] as String, iconSize: 56),
            )),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, 0),
            child: Text(a['description'] ?? '', style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.lg, Sp.lg, 0),
            child: LayoutBuilder(builder: (context, c) => TileGrid(
              columns: c.maxWidth >= 720 ? 4 : 2,
              children: [
                MetricTile(label: 'Avg. price / sq ft', value: aed(ind['avg_price_sqft']?['value']),
                    delta: toNum(pc?['change_pct']), basis: _period(ind['avg_price_sqft'])),
                MetricTile(label: 'Avg. annual rent', value: aed(ind['avg_annual_rent']?['value'], compact: true),
                    delta: toNum(rc?['change_pct']), basis: _period(ind['avg_annual_rent'])),
                MetricTile(label: 'Gross yield (est.)', value: pct(ind['gross_yield_pct']?['value']), basis: _period(ind['gross_yield_pct'])),
                MetricTile(label: 'Transactions (month)', value: '${toNum(ind['transactions']?['value'])?.round() ?? '—'}',
                    basis: _period(ind['transactions'])),
              ],
            )),
          ),
          Padding(padding: const EdgeInsets.symmetric(horizontal: Sp.lg), child: SourceFootnote(sources)),
          ResponsiveGrid(minTileWidth: 520, maxColumns: 2, spacing: 0, runSpacing: 0, children: [
            _chartCard(context, 'Property price trend', 'Average price per sq ft (AED)', series['avg_price_sqft'], context.aq.accent),
            _chartCard(context, 'Rental price trend', 'Average annual rent (AED)', series['avg_annual_rent'], context.aq.positive),
            _chartCard(context, 'Transaction activity', 'Monthly transactions', series['transactions'], context.aq.premium),
            _chartCard(context, 'Gross rental yield', 'Estimated, %', series['gross_yield_pct'], AqColors.royal),
          ]),
          if ((a['property_type_mix'] as List).isNotEmpty) ...[
            const SectionHeader('Property types on Aqariq'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
                for (final t in a['property_type_mix']) Chip(label: Text('${titleCase(t['type'])} · ${t['count']}')),
              ]),
            ),
          ],
          ResponsiveGrid(minTileWidth: 420, maxColumns: 2, spacing: 0, runSpacing: 0, children: [
            for (final (title, icon, key) in [
              ('Transport access', Icons.directions_transit_outlined, 'transport'),
              ('Amenities', Icons.local_mall_outlined, 'amenities'),
              ('Nearby business districts', Icons.business_center_outlined, 'business_districts'),
              ('Infrastructure developments', Icons.construction_outlined, 'infrastructure'),
            ])
              if ((a[key] as List?)?.isNotEmpty ?? false) _list(context, title, icon, a[key]),
          ]),
          Padding(
            padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.xl, Sp.lg, 0),
            child: Row(children: [
              Expanded(
                child: FilledButton.icon(
                  icon: const Icon(Icons.auto_awesome_rounded, size: 18),
                  label: const Text('AI area analysis'),
                  onPressed: () => context.go(Uri(path: '/ai', queryParameters: {
                    'q': 'Give me an investment analysis of ${a['name']} using the latest platform data.',
                  }).toString()),
                ),
              ),
              const SizedBox(width: Sp.sm),
              Expanded(
                child: OutlinedButton(onPressed: () => context.go('/explore?area=$slug'), child: const Text('View properties')),
              ),
            ]),
          ),
          Disclaimer(text: a['note'] ?? 'Historical data. Not a forecast.'),
        ]);
      }),
    );
  }

  static String? _period(Object? m) => m is Map ? 'Period ${monthLabel(m['period'])}' : 'No data';

  Widget _chartCard(BuildContext context, String title, String subtitle, List? s, Color color) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SectionHeader(title, subtitle: subtitle),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(Sp.sm, Sp.lg, Sp.lg, Sp.sm),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  TrendChart(series: [SeriesData(title, SeriesData.fromApi(s), color)], height: 180),
                  if (s != null && s.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(left: Sp.sm),
                      child: Text('Source: ${s.last['source_name']} · ${monthLabel(s.first['period'])} – ${monthLabel(s.last['period'])}',
                          style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
                    ),
                ]),
              ),
            ),
          ),
        ],
      );

  Widget _list(BuildContext context, String title, IconData icon, List? items) {
    if (items == null || items.isEmpty) return const SizedBox.shrink();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SectionHeader(title),
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        child: Card(
          child: Column(children: [
            for (final i in items) ListTile(dense: true, leading: Icon(icon, size: 20), title: Text('$i')),
          ]),
        ),
      ),
    ]);
  }
}
