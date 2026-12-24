import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/auth.dart';
import '../../core/format.dart';
import '../../core/theme.dart';
import '../../core/responsive.dart';
import '../../widgets/area_photo.dart';
import '../../widgets/charts.dart';
import '../../widgets/common.dart';
import '../../widgets/property_card.dart';

final homeProvider = FutureProvider.autoDispose<Map<String, dynamic>>(
  (ref) => ref.watch(apiProvider).get<Map<String, dynamic>>('/home'),
);

final unreadCountProvider = FutureProvider.autoDispose<int>((ref) async {
  final r = await ref.watch(apiProvider).get<Map<String, dynamic>>('/notifications', query: {'unread_only': true});
  return (r['unread'] as num).toInt();
});

final areaTrendProvider = FutureProvider.autoDispose.family<Map<String, dynamic>, String>(
  (ref, slug) => ref.watch(apiProvider).get<Map<String, dynamic>>('/areas/$slug'),
);

final homeAreasProvider = FutureProvider.autoDispose<List<dynamic>>(
  (ref) => ref.watch(apiProvider).get<List<dynamic>>('/areas'),
);

String _greeting() {
  final h = DateTime.now().hour;
  return h < 12 ? 'Good Morning' : (h < 17 ? 'Good Afternoon' : 'Good Evening');
}

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final home = ref.watch(homeProvider);
    final auth = ref.watch(authProvider);
    return Scaffold(
      appBar: AppBar(
        titleSpacing: Sp.lg,
        title: RailScope.visible(context)
            ? null
            : const Row(children: [LogoMark(size: 30), SizedBox(width: Sp.sm), Wordmark(size: 15)]),
        actions: [
          IconButton(tooltip: 'Search', icon: const Icon(Icons.search_rounded), onPressed: () => context.go('/explore')),
          const _NotificationBell(),
          Padding(
            padding: const EdgeInsets.only(right: Sp.md),
            child: InkWell(
              customBorder: const CircleBorder(),
              onTap: () => context.push('/profile'),
              child: CircleAvatar(
                radius: 17,
                backgroundColor: AqColors.navy,
                child: Text(auth.firstName.isEmpty ? '?' : auth.firstName[0].toUpperCase(),
                    style: const TextStyle(color: AqColors.gold, fontWeight: FontWeight.w700)),
              ),
            ),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(homeProvider.future),
        child: AsyncView(
          home,
          onRetry: () => ref.invalidate(homeProvider),
          data: (d) => ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.sm, Sp.lg, 0),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${_greeting()}, ${d['greeting_name']}', style: context.text.headlineSmall),
                const SizedBox(height: 2),
                Text('Your Dubai Investment Intelligence Dashboard',
                    style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
              ]),
            ),
            _MarketOverview(d['market_overview'] as Map<String, dynamic>),
            if (d['ai_insight'] != null) _InsightCard(d['ai_insight'] as Map<String, dynamic>),
            SectionHeader('Explore Dubai areas', subtitle: 'Latest average price per sq ft',
                action: 'All areas', onAction: () => context.push('/market')),
            const _AreaCarousel(),
            SectionHeader('Recommended for you', subtitle: 'Based on your budget and preferred areas',
                action: 'See all', onAction: () => context.go('/explore')),
            _HorizontalCards(d['recommended'] as List),
            if ((d['opportunities'] as List).isNotEmpty) ...[
              const SectionHeader('Investment opportunities', subtitle: 'Highest estimated gross yield among your matches'),
              _Opportunities(d['opportunities'] as List),
            ],
            SectionHeader('Market trends', action: 'Market intelligence', onAction: () => context.push('/market')),
            const _TrendsCard(),
            _ContinueResearch(d['continue_research'] as Map<String, dynamic>),
            const Disclaimer(),
          ]),
        ),
      ),
    );
  }
}

class _NotificationBell extends ConsumerWidget {
  const _NotificationBell();
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final n = ref.watch(unreadCountProvider).value ?? 0;
    return IconButton(
      tooltip: 'Notifications',
      onPressed: () async {
        await context.push('/notifications');
        ref.invalidate(unreadCountProvider);
      },
      icon: Badge(isLabelVisible: n > 0, label: Text('$n'), child: const Icon(Icons.notifications_none_rounded)),
    );
  }
}

class _MarketOverview extends StatelessWidget {
  const _MarketOverview(this.m);
  final Map<String, dynamic> m;

  @override
  Widget build(BuildContext context) {
    final move = toNum(m['price_movement_12m_pct']?['value']);
    final tiles = [
      MetricTile(label: 'Avg. price / sq ft', value: aed(m['average_price_per_sqft']?['value']), icon: Icons.sell_outlined),
      MetricTile(label: 'Avg. gross rental yield', value: pct(m['average_gross_yield_pct']?['value']), icon: Icons.percent_rounded),
      MetricTile(
        label: 'Price movement (12m)',
        value: pct(move, signed: true),
        icon: Icons.show_chart_rounded,
        basis: 'Avg. of area price/sq ft changes',
      ),
      MetricTile(label: 'Active opportunities', value: '${m['active_opportunities']?['value'] ?? '—'}', icon: Icons.apartment_rounded),
    ];
    final periods = (m['periods'] as List?)?.cast<String>() ?? [];
    return Padding(
      padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.xl, Sp.lg, 0),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Market overview', style: context.text.titleLarge),
        const SizedBox(height: Sp.md),
        LayoutBuilder(builder: (context, c) => TileGrid(columns: c.maxWidth >= 720 ? 4 : 2, children: tiles)),
        Text(
          'Scope: ${m['geographic_scope']}${periods.isNotEmpty ? ' · latest period ${monthLabel(periods.last)}' : ''}',
          style: context.text.bodySmall!.copyWith(color: context.aq.textMuted),
        ),
        SourceFootnote(m['sources'] as List? ?? []),
      ]),
    );
  }
}

class _InsightCard extends StatelessWidget {
  const _InsightCard(this.i);
  final Map<String, dynamic> i;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.xl, Sp.lg, 0),
        child: Container(
          decoration: BoxDecoration(
            color: AqColors.navy,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AqColors.gold.withValues(alpha: .35)),
          ),
          padding: const EdgeInsets.all(Sp.lg),
          child: Theme(
            data: buildTheme(Brightness.dark),
            child: Builder(builder: (context) {
              return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  const Icon(Icons.auto_awesome_rounded, color: AqColors.gold, size: 18),
                  const SizedBox(width: Sp.sm),
                  Text('AI INVESTMENT INSIGHT', style: context.text.labelSmall!.copyWith(color: AqColors.gold, letterSpacing: 1.2)),
                  const Spacer(),
                  const Pill('Historical data', color: AqColors.royalLight),
                ]),
                const SizedBox(height: Sp.md),
                Text(i['headline'], style: context.text.titleLarge),
                const SizedBox(height: Sp.sm),
                Text(i['detail'], style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
                if (i['source'] != null) SourceFootnote([i['source']]),
                const SizedBox(height: Sp.lg),
                Row(children: [
                  Expanded(
                    child: FilledButton(
                      style: FilledButton.styleFrom(backgroundColor: AqColors.gold, foregroundColor: AqColors.navy),
                      onPressed: () => context.push('/area/${i['area_slug']}'),
                      child: const Text('Analyse Area'),
                    ),
                  ),
                  const SizedBox(width: Sp.sm),
                  Expanded(
                    child: OutlinedButton(
                      onPressed: () => context.go('/explore?area=${i['area_slug']}'),
                      child: const Text('Explore Properties'),
                    ),
                  ),
                ]),
              ]);
            }),
          ),
        ),
      );
}

class _HorizontalCards extends StatelessWidget {
  const _HorizontalCards(this.items);
  final List items;
  @override
  Widget build(BuildContext context) {
    if (items.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(horizontal: Sp.lg),
        child: Card(child: EmptyState(icon: Icons.search_off_rounded, title: 'No matches yet',
            message: 'Adjust your budget or areas in Profile to see recommendations.')),
      );
    }
    return SizedBox(
      height: 336,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        itemCount: items.length,
        separatorBuilder: (_, _) => const SizedBox(width: Sp.md),
        itemBuilder: (_, i) => PropertyCard(items[i] as Map<String, dynamic>, width: 280),
      ),
    );
  }
}

class _Opportunities extends StatelessWidget {
  const _Opportunities(this.items);
  final List items;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        child: ResponsiveGrid(minTileWidth: 420, spacing: Sp.sm, runSpacing: Sp.sm, maxColumns: 3, children: [
          for (final p in items.cast<Map<String, dynamic>>())
            Padding(
              padding: EdgeInsets.zero,
              child: PropertyListTile(p,
                  trailing: Padding(
                    padding: const EdgeInsets.only(right: Sp.md),
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Text(pct(p['gross_yield_pct']), style: context.text.titleMedium!.copyWith(color: context.aq.positive)),
                      Text('gross', style: context.text.labelSmall!.copyWith(color: context.aq.textMuted)),
                    ]),
                  )),
            ),
        ]),
      );
}

class _TrendsCard extends ConsumerStatefulWidget {
  const _TrendsCard();
  @override
  ConsumerState<_TrendsCard> createState() => _TrendsCardState();
}

class _TrendsCardState extends ConsumerState<_TrendsCard> {
  String _area = 'dubai-marina';
  String _metric = 'avg_price_sqft';

  @override
  Widget build(BuildContext context) {
    final data = ref.watch(areaTrendProvider(_area));
    const metrics = {'avg_price_sqft': 'Price / sq ft', 'avg_annual_rent': 'Rent', 'transactions': 'Transactions'};
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(Sp.lg),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: SegmentedButton<String>(
                showSelectedIcon: false,
                segments: [for (final e in metrics.entries) ButtonSegment(value: e.key, label: SegLabel(e.value))],
                selected: {_metric},
                onSelectionChanged: (s) => setState(() => _metric = s.first),
              ),
            ),
            const SizedBox(height: Sp.sm),
            DropdownButton<String>(
              value: _area,
              isExpanded: true,
              underline: const SizedBox.shrink(),
              items: const [
                DropdownMenuItem(value: 'dubai-marina', child: Text('Dubai Marina')),
                DropdownMenuItem(value: 'downtown-dubai', child: Text('Downtown Dubai')),
                DropdownMenuItem(value: 'business-bay', child: Text('Business Bay')),
                DropdownMenuItem(value: 'dubai-hills-estate', child: Text('Dubai Hills Estate')),
                DropdownMenuItem(value: 'jumeirah-village-circle', child: Text('Jumeirah Village Circle')),
                DropdownMenuItem(value: 'palm-jumeirah', child: Text('Palm Jumeirah')),
              ],
              onChanged: (v) => setState(() => _area = v!),
            ),
            AsyncView(
              data,
              loading: const Skeleton(height: 200),
              data: (a) {
                final series = (a['series'] as Map)[_metric] as List;
                return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  TrendChart(series: [SeriesData(metrics[_metric]!, SeriesData.fromApi(series), context.aq.accent)]),
                  if (series.isNotEmpty)
                    SourceFootnote([{'name': series.last['source_name'], 'is_demo': (a['indicators']?['avg_price_sqft']?['source']?['is_demo'] ?? false)}],
                        period: '${monthLabel(series.first['period'])} – ${monthLabel(series.last['period'])}'),
                ]);
              },
            ),
          ]),
        ),
      ),
    );
  }
}

class _ContinueResearch extends StatelessWidget {
  const _ContinueResearch(this.c);
  final Map<String, dynamic> c;

  @override
  Widget build(BuildContext context) {
    final saved = c['saved_properties'] as List;
    final comps = c['comparisons'] as List;
    final sessions = c['ai_sessions'] as List;
    if (saved.isEmpty && comps.isEmpty && sessions.isEmpty) return const SizedBox.shrink();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SectionHeader('Continue your research', action: 'Watchlist', onAction: () => context.push('/watchlist')),
      if (saved.isNotEmpty) _HorizontalCards(saved),
      Padding(
        padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.md, Sp.lg, 0),
        child: Column(children: [
          for (final cmp in comps)
            Card(
              margin: const EdgeInsets.only(bottom: Sp.sm),
              child: ListTile(
                leading: const Icon(Icons.compare_arrows_rounded),
                title: Text(cmp['name']),
                subtitle: Text('${cmp['count']} properties'),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => context.go('/compare'),
              ),
            ),
          for (final s in sessions)
            Card(
              margin: const EdgeInsets.only(bottom: Sp.sm),
              child: ListTile(
                leading: const Icon(Icons.auto_awesome_outlined),
                title: Text(s['title'], maxLines: 1, overflow: TextOverflow.ellipsis),
                subtitle: const Text('AI conversation'),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => context.go('/ai?session=${s['id']}'),
              ),
            ),
        ]),
      ),
    ]);
  }
}


class _AreaCarousel extends ConsumerWidget {
  const _AreaCarousel();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final areas = ref.watch(homeAreasProvider);
    return SizedBox(
      height: 190,
      child: AsyncView(areas, onRetry: () => ref.invalidate(homeAreasProvider), data: (list) {
        // Photographed areas first, then the rest, each alphabetical (API order).
        final sorted = [
          ...list.where((a) => (a['image_url'] as String?)?.isNotEmpty == true),
          ...list.where((a) => (a['image_url'] as String?)?.isNotEmpty != true),
        ];
        return ListView.separated(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          itemCount: sorted.length,
          separatorBuilder: (_, _) => const SizedBox(width: Sp.md),
          itemBuilder: (context, i) {
            final a = sorted[i];
            final ppsf = a['avg_price_sqft']?['value'];
            return SizedBox(
              width: 260,
              child: Material(
                color: Colors.transparent,
                borderRadius: BorderRadius.circular(14),
                clipBehavior: Clip.antiAlias,
                child: InkWell(
                  onTap: () => context.push('/area/${a['slug']}'),
                  child: Stack(fit: StackFit.expand, children: [
                    AreaPhoto(url: a['image_url'] as String?, name: a['name'] as String, iconSize: 44),
                    const DecoratedBox(
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                          colors: [Colors.transparent, Color(0xCC000000)],
                          stops: [0.45, 1],
                        ),
                      ),
                    ),
                    Positioned(
                      left: Sp.md,
                      right: Sp.md,
                      bottom: Sp.md,
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(a['name'] as String,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: context.text.titleMedium!.copyWith(color: Colors.white, fontWeight: FontWeight.w700)),
                        if (ppsf != null)
                          Text('${aed(ppsf)} / sq ft',
                              style: context.text.bodySmall!.copyWith(color: Colors.white.withValues(alpha: 0.9))),
                      ]),
                    ),
                  ]),
                ),
              ),
            );
          },
        );
      }),
    );
  }
}
