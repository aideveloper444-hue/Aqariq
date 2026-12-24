import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/responsive.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/property_card.dart';

final propertyProvider = FutureProvider.autoDispose.family<Map<String, dynamic>, String>(
  (ref, id) => ref.watch(apiProvider).get<Map<String, dynamic>>('/properties/$id'),
);

final analysisProvider = FutureProvider.autoDispose.family<Map<String, dynamic>, String>(
  (ref, id) => ref.watch(apiProvider).get<Map<String, dynamic>>('/properties/$id/analysis'),
);

class PropertyDetailScreen extends ConsumerWidget {
  const PropertyDetailScreen({super.key, required this.id});
  final String id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(propertyProvider(id));
    return Scaffold(
      body: AsyncView(
        value,
        onRetry: () => ref.invalidate(propertyProvider(id)),
        loading: const _DetailSkeleton(),
        data: (p) => _Detail(p),
      ),
    );
  }
}

class _DetailSkeleton extends StatelessWidget {
  const _DetailSkeleton();
  @override
  Widget build(BuildContext context) => ListView(children: const [
        Skeleton(height: 280, radius: 0),
        Padding(padding: EdgeInsets.all(Sp.lg), child: Skeleton(height: 28, width: 200)),
        Padding(padding: EdgeInsets.symmetric(horizontal: Sp.lg), child: Skeleton(height: 120)),
      ]);
}

class _Detail extends ConsumerWidget {
  const _Detail(this.p);
  final Map<String, dynamic> p;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = context.aq;
    final fin = p['financials'] as Map<String, dynamic>?;
    final images = (p['images'] as List?)?.cast<String>() ?? [];
    final header = Padding(
      padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.lg, Sp.lg, 0),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Wrap(spacing: 6, runSpacing: 6, children: [
          VerificationBadge(p['verification_status']),
          if (p['is_demo_data'] == true) const DemoBadge(),
          Pill(p['completion_status'] == 'off_plan' ? 'Off-plan' : 'Ready',
              color: p['completion_status'] == 'off_plan' ? t.premium : t.accent),
        ]),
        const SizedBox(height: Sp.md),
        Text(aed(p['asking_price']), style: context.text.headlineMedium),
        const SizedBox(height: Sp.xs),
        Text(p['title'], style: context.text.titleMedium),
        const SizedBox(height: 2),
        InkWell(
          onTap: () => context.push('/area/${p['area']['slug']}'),
          child: Row(children: [
            Icon(Icons.place_outlined, size: 16, color: t.accent),
            const SizedBox(width: 4),
            Flexible(
              child: Text([p['project_name'], p['area']['name']].whereType<String>().join(', '),
                  style: context.text.bodyMedium!.copyWith(color: t.accent)),
            ),
          ]),
        ),
        const SizedBox(height: Sp.lg),
        _SpecGrid(p),
      ]),
    );
    // Left: what the property is. Right: the numbers. Stacked on phones, side by side on wide screens.
    final left = <Widget>[
      header,
      if ((p['description'] as String?)?.isNotEmpty == true) ...[
        const SectionHeader('About this property'),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          child: Text(p['description'], style: context.text.bodyMedium),
        ),
      ],
      if (p['developer_profile'] != null) ...[
        const SectionHeader('Developer'),
        _Developer(p['developer_profile'], p['project']),
      ],
    ];
    final right = <Widget>[
      const SectionHeader('Financial overview', subtitle: 'Estimates use the standard assumptions below'),
      _Financials(p, fin),
      const SectionHeader('Investment analysis'),
      _AnalysisTeaser(p['id']),
    ];
    final wide = context.screenWidth >= 1000;
    return Stack(children: [
      CustomScrollView(slivers: [
        SliverAppBar(
          pinned: true,
          expandedHeight: wide ? 440 : 280,
          backgroundColor: AqColors.navy,
          foregroundColor: Colors.white,
          actions: [SaveButton(propertyId: p['id'], onDark: true), const SizedBox(width: Sp.sm)],
          flexibleSpace: FlexibleSpaceBar(background: _Gallery(images: images, floorPlans: (p['floor_plans'] as List?)?.cast<String>() ?? [])),
        ),
        if (wide)
          SliverToBoxAdapter(
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Expanded(flex: 3, child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: left)),
              Expanded(flex: 2, child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: right)),
            ]),
          )
        else ...[
          SliverToBoxAdapter(child: header),
          // Phone order: header, financials, about, developer, analysis.
          for (final w in [...right.take(2), ...left.skip(1), ...right.skip(2)]) SliverToBoxAdapter(child: w),
        ],
        if ((p['similar'] as List).isNotEmpty) ...[
          const SliverToBoxAdapter(child: SectionHeader('Similar properties')),
          SliverToBoxAdapter(
            child: SizedBox(
              height: 336,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
                itemCount: (p['similar'] as List).length,
                separatorBuilder: (_, _) => const SizedBox(width: Sp.md),
                itemBuilder: (_, i) => PropertyCard(p['similar'][i], width: 280),
              ),
            ),
          ),
        ],
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.lg, Sp.lg, 0),
            child: SourceFootnote([p['source']]),
          ),
        ),
        if (p['permit_number'] != null)
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Text('Advertising permit: ${p['permit_number']}', style: context.text.bodySmall!.copyWith(color: t.textMuted)),
            ),
          ),
        const SliverToBoxAdapter(child: Disclaimer()),
        const SliverToBoxAdapter(child: SizedBox(height: 96)),
      ]),
      Positioned(left: 0, right: 0, bottom: 0, child: _ActionBar(p)),
    ]);
  }
}

class _Gallery extends StatefulWidget {
  const _Gallery({required this.images, required this.floorPlans});
  final List<String> images, floorPlans;
  @override
  State<_Gallery> createState() => _GalleryState();
}

class _GalleryState extends State<_Gallery> {
  int _i = 0;
  @override
  Widget build(BuildContext context) {
    final all = [...widget.images, ...widget.floorPlans];
    if (all.isEmpty) return const PropertyImage(height: 330, radius: 0);
    return Stack(children: [
      PageView.builder(
        itemCount: all.length,
        onPageChanged: (i) => setState(() => _i = i),
        itemBuilder: (_, i) => PropertyImage(url: all[i], height: 330, radius: 0),
      ),
      Positioned(
        right: Sp.md,
        bottom: Sp.md,
        child: Pill('${_i + 1}/${all.length}${_i >= widget.images.length ? ' · Floor plan' : ''}', color: Colors.white),
      ),
    ]);
  }
}

class _SpecGrid extends StatelessWidget {
  const _SpecGrid(this.p);
  final Map<String, dynamic> p;
  @override
  Widget build(BuildContext context) {
    final items = [
      (Icons.bed_outlined, 'Bedrooms', beds(p['bedrooms'])),
      (Icons.bathtub_outlined, 'Bathrooms', '${p['bathrooms']}'),
      (Icons.square_foot_rounded, 'Size', sqft(p['size_sqft'])),
      (Icons.apartment_rounded, 'Type', titleCase(p['property_type'])),
      (Icons.event_available_outlined, 'Completion',
          p['completion_status'] == 'ready' ? 'Ready' : (p['completion_date'] != null ? 'Est. ${shortDate(p['completion_date'])}' : 'Off-plan')),
      (Icons.chair_outlined, 'Furnishing', p['furnished'] == true ? 'Furnished' : 'Unfurnished'),
    ];
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: Sp.md),
        child: LayoutBuilder(builder: (context, c) => Wrap(children: [
          for (final (icon, label, value) in items)
            SizedBox(
              width: (c.maxWidth - 2) / (c.maxWidth >= 600 ? 6 : 3),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: Sp.sm, horizontal: Sp.sm),
                child: Column(children: [
                  Icon(icon, color: context.aq.textMuted, size: 20),
                  const SizedBox(height: 4),
                  Text(value, style: context.text.titleSmall, textAlign: TextAlign.center, maxLines: 2, overflow: TextOverflow.ellipsis),
                  Text(label, style: context.text.labelSmall!.copyWith(color: context.aq.textMuted)),
                ]),
              ),
            ),
        ])),
      ),
    );
  }
}

class _Financials extends StatelessWidget {
  const _Financials(this.p, this.fin);
  final Map<String, dynamic> p;
  final Map<String, dynamic>? fin;

  @override
  Widget build(BuildContext context) {
    if (fin == null) {
      return Padding(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              KeyValueRow('Asking price', aed(p['asking_price']), emphasise: true),
              KeyValueRow('Price per sq ft', aed(p['price_per_sqft'])),
              const SizedBox(height: Sp.sm),
              Text('No rental data is available for this property or comparable units, so yields are not shown.',
                  style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
            ]),
          ),
        ),
      );
    }
    Widget row(String label, String key, String Function(Object?) fmt) {
      final m = fin![key] as Map<String, dynamic>;
      return KeyValueRow(label, fmt(m['value']), trailing: BasisLabel(m['basis'] as String));
    }

    final a = fin!['assumptions'] as Map<String, dynamic>;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.md, Sp.lg, Sp.sm),
          child: Column(children: [
            row('Asking price', 'asking_price', aed),
            row('Price per sq ft', 'price_per_sqft', aed),
            row('Est. annual rental income', 'estimated_annual_rent', aed),
            row('Est. gross rental yield', 'gross_yield_pct', pct),
            row('Est. net rental yield', 'net_yield_pct', pct),
            row('Est. total acquisition cost', 'total_acquisition_cost', aed),
            Theme(
              data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
              child: ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text('Assumptions', style: context.text.labelLarge),
                children: [
                  for (final e in a.entries) KeyValueRow(titleCase(e.key), '${e.value}'),
                  const SizedBox(height: Sp.sm),
                ],
              ),
            ),
          ]),
        ),
      ),
    );
  }
}

class _Developer extends StatelessWidget {
  const _Developer(this.d, this.project);
  final Map<String, dynamic> d;
  final Map<String, dynamic>? project;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                CircleAvatar(
                  backgroundColor: AqColors.navy,
                  child: Text(d['name'][0], style: const TextStyle(color: AqColors.gold, fontWeight: FontWeight.w700)),
                ),
                const SizedBox(width: Sp.md),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(d['name'], style: context.text.titleMedium),
                    if (d['established_year'] != null)
                      Text('Established ${d['established_year']}', style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
                  ]),
                ),
                VerificationBadge(d['verification_status']),
              ]),
              if (d['description'] != null) ...[
                const SizedBox(height: Sp.md),
                Text(d['description'], style: context.text.bodyMedium),
              ],
              if (project != null) ...[
                const Divider(height: Sp.xl),
                KeyValueRow('Project', project!['name']),
                KeyValueRow('Project status', titleCase(project!['status'])),
                if (project!['expected_completion'] != null)
                  KeyValueRow('Expected completion', shortDate(project!['expected_completion'])),
              ],
            ]),
          ),
        ),
      );
}

class _AnalysisTeaser extends ConsumerWidget {
  const _AnalysisTeaser(this.id);
  final String id;
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final a = ref.watch(analysisProvider(id));
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
      child: Card(
        child: InkWell(
          borderRadius: BorderRadius.circular(10),
          onTap: () => context.push('/property/$id/analysis'),
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: a.when(
              loading: () => const Skeleton(height: 60),
              error: (e, _) => Text(e.toString()),
              data: (d) {
                final overall = d['locked'] == true ? d['overall'] : d['score']['overall'];
                final conf = d['locked'] == true ? d['confidence_level'] : d['score']['confidence_level'];
                return Row(children: [
                  ScoreRing(score: overall as int?),
                  const SizedBox(width: Sp.lg),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Investment score', style: context.text.titleMedium),
                      Text('Data confidence: ${titleCase(conf)}', style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
                      const SizedBox(height: 4),
                      Text(d['locked'] == true ? 'Upgrade for the full breakdown →' : 'See how this is calculated →',
                          style: context.text.labelMedium!.copyWith(color: context.aq.accent)),
                    ]),
                  ),
                ]);
              },
            ),
          ),
        ),
      ),
    );
  }
}

class ScoreRing extends StatelessWidget {
  const ScoreRing({super.key, required this.score, this.size = 64});
  final int? score;
  final double size;
  @override
  Widget build(BuildContext context) {
    final s = score;
    final c = s == null ? context.aq.textMuted : (s >= 70 ? context.aq.positive : (s >= 45 ? context.aq.premium : context.aq.negative));
    return SizedBox(
      width: size,
      height: size,
      child: Stack(alignment: Alignment.center, children: [
        SizedBox(
          width: size,
          height: size,
          child: CircularProgressIndicator(value: (s ?? 0) / 100, strokeWidth: 6, color: c, backgroundColor: context.aq.line),
        ),
        Text(s?.toString() ?? 'N/A', style: context.text.titleLarge!.copyWith(color: c, fontSize: s == null ? 14 : 20)),
      ]),
    );
  }
}

class _ActionBar extends StatelessWidget {
  const _ActionBar(this.p);
  final Map<String, dynamic> p;
  @override
  Widget build(BuildContext context) {
    final rent = p['financials']?['estimated_annual_rent']?['value'];
    return Container(
      decoration: BoxDecoration(color: context.aq.surface, border: Border(top: BorderSide(color: context.aq.line))),
      padding: EdgeInsets.fromLTRB(Sp.md, Sp.sm, Sp.md, Sp.sm + MediaQuery.paddingOf(context).bottom),
      child: Row(children: [
        CompareToggle(property: p),
        IconButton(
          tooltip: 'Calculate ROI',
          icon: const Icon(Icons.calculate_outlined),
          onPressed: () => context.push(Uri(path: '/calculator', queryParameters: {
            'price': '${p['asking_price']}',
            if (rent != null) 'rent': '$rent',
            'service': '${(toNum(p['service_charge_per_sqft']) ?? 0) * (toNum(p['size_sqft']) ?? 0)}',
            'property': p['id'],
          }).toString()),
        ),
        IconButton(
          tooltip: 'Ask AI',
          icon: const Icon(Icons.auto_awesome_outlined),
          onPressed: () => context.go(Uri(path: '/ai', queryParameters: {
            'property': p['id'],
            'q': 'Analyse this property: ${p['title']}',
          }).toString()),
        ),
        const SizedBox(width: Sp.sm),
        Expanded(
          child: FilledButton(
            onPressed: p['has_broker'] == true
                ? () => showModalBottomSheet(context: context, isScrollControlled: true, builder: (_) => ContactAgentSheet(property: p))
                : null,
            child: const Text('Contact Licensed Agent', maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
        ),
      ]),
    );
  }
}

/// Screen 26 – Broker contact with explicit consent.
class ContactAgentSheet extends ConsumerStatefulWidget {
  const ContactAgentSheet({super.key, required this.property});
  final Map<String, dynamic> property;
  @override
  ConsumerState<ContactAgentSheet> createState() => _ContactAgentSheetState();
}

class _ContactAgentSheetState extends ConsumerState<ContactAgentSheet> {
  String _pref = 'email';
  bool _consent = false, _busy = false;
  final _msg = TextEditingController();
  late final _options = ref.read(apiProvider).get<Map<String, dynamic>>('/properties/${widget.property['id']}/contact-options');

  @override
  void dispose() {
    _msg.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
        padding: EdgeInsets.fromLTRB(Sp.xl, 0, Sp.xl, Sp.xl + MediaQuery.viewInsetsOf(context).bottom),
        child: FutureBuilder(
          future: _options,
          builder: (context, snap) {
            if (snap.hasError) return ErrorState(snap.error!);
            if (!snap.hasData) return const SizedBox(height: 200, child: Center(child: CircularProgressIndicator()));
            final o = snap.data!;
            final r = o['recipient'] as Map<String, dynamic>?;
            if (r == null) {
              return const EmptyState(icon: Icons.person_off_outlined, title: 'No licensed partner yet',
                  message: 'We can\'t connect you for this listing at the moment.');
            }
            return SingleChildScrollView(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Text('Contact a licensed professional', style: context.text.titleLarge),
                const SizedBox(height: Sp.md),
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.badge_outlined),
                    title: Text(r['name']),
                    subtitle: Text([
                      titleCase(r['type']),
                      if (r['licence_number'] != null) 'Licence ${r['licence_number']}',
                      if (r['licence_authority'] != null) r['licence_authority'],
                    ].join(' · ')),
                    trailing: r['verified'] == true ? const VerificationBadge('verified') : const VerificationBadge('pending'),
                  ),
                ),
                const SizedBox(height: Sp.md),
                Text('Property of interest', style: context.text.labelMedium!.copyWith(color: context.aq.textMuted)),
                Text(o['property']['title'], style: context.text.titleSmall),
                const SizedBox(height: Sp.lg),
                Text('Contact preference', style: context.text.labelLarge),
                const SizedBox(height: Sp.sm),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'email', label: SegLabel('Email'), icon: Icon(Icons.mail_outline)),
                    ButtonSegment(value: 'phone', label: SegLabel('Phone'), icon: Icon(Icons.call_outlined)),
                    ButtonSegment(value: 'whatsapp', label: SegLabel('WhatsApp'), icon: Icon(Icons.chat_outlined)),
                  ],
                  selected: {_pref},
                  onSelectionChanged: (s) => setState(() => _pref = s.first),
                ),
                const SizedBox(height: Sp.md),
                TextField(controller: _msg, maxLines: 3, maxLength: 1000, decoration: const InputDecoration(hintText: 'Message (optional)')),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  value: _consent,
                  onChanged: (v) => setState(() => _consent = v!),
                  title: Text(
                    'I consent to share my ${(o['shared_fields'] as List).join(', ')} with ${r['name']} so they can contact me about this property.',
                    style: context.text.bodySmall,
                  ),
                ),
                const SizedBox(height: Sp.md),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: !_consent || _busy
                        ? null
                        : () async {
                            setState(() => _busy = true);
                            final ok = await runAction(context, () => ref.read(apiProvider).post('/leads', {
                                  'property_id': widget.property['id'],
                                  'contact_preference': _pref,
                                  'message': _msg.text.trim().isEmpty ? null : _msg.text.trim(),
                                  'consent_to_share_contact': true,
                                }));
                            if (!context.mounted) return;
                            setState(() => _busy = false);
                            if (ok != null) {
                              Navigator.pop(context);
                              showMessage(context, 'Request sent. ${r['name']} will contact you.');
                            }
                          },
                    child: const Text('Send request'),
                  ),
                ),
              ]),
            );
          },
        ),
      );
}

/// Screen 15 – Investment analysis with score explanations.
class PropertyAnalysisScreen extends ConsumerWidget {
  const PropertyAnalysisScreen({super.key, required this.id});
  final String id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final a = ref.watch(analysisProvider(id));
    final p = ref.watch(propertyProvider(id)).value;
    return Scaffold(
      appBar: AppBar(title: const Text('Investment analysis')),
      body: AsyncView(a, onRetry: () => ref.invalidate(analysisProvider(id)), data: (d) {
        if (d['locked'] == true) {
          return ListView(padding: const EdgeInsets.all(Sp.lg), children: [
            Center(child: ScoreRing(score: d['overall'], size: 96)),
            const SizedBox(height: Sp.lg),
            EmptyState(icon: Icons.lock_outline_rounded, title: 'Full analysis is a Premium feature', message: d['message'],
                action: 'View plans', onAction: () => context.push('/plans')),
          ]);
        }
        final s = d['score'] as Map<String, dynamic>;
        final comps = s['components'] as Map<String, dynamic>;
        final cash = d['cash_flow'] as Map<String, dynamic>?;
        const names = {
          'rental_potential': 'Rental potential',
          'price_competitiveness': 'Price competitiveness',
          'location': 'Location assessment',
          'developer_project_risk': 'Developer / project risk',
          'data_confidence': 'Data confidence',
        };
        return ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
          if (p != null)
            Padding(padding: const EdgeInsets.all(Sp.lg), child: PropertyListTile({...p, 'image': p['image']})),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(Sp.lg),
                child: Row(children: [
                  ScoreRing(score: s['overall'], size: 84),
                  const SizedBox(width: Sp.lg),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Overall investment score', style: context.text.titleMedium),
                      Text('Confidence: ${titleCase(s['confidence_level'])} · data coverage ${s['data_coverage_pct']}%',
                          style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
                      if (s['overall_note'] != null) Text(s['overall_note'], style: context.text.bodySmall),
                    ]),
                  ),
                ]),
              ),
            ),
          ),
          const SectionHeader('Score breakdown', subtitle: 'Each component shows its inputs and rule'),
          for (final e in comps.entries)
            Padding(
              padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.sm),
              child: _ComponentCard(name: names[e.key] ?? e.key, weight: s['weights'][e.key], c: e.value),
            ),
          if (cash != null) ...[
            const SectionHeader('Cash-flow analysis', subtitle: 'Cash purchase under standard assumptions'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(Sp.lg),
                  child: Column(children: [
                    KeyValueRow('Total purchase cost', aed(cash['total_purchase_cost'])),
                    KeyValueRow('Annual gross rent', aed(cash['annual_gross_rent'])),
                    KeyValueRow('Effective rental income', aed(cash['effective_rental_income'])),
                    KeyValueRow('Operating expenses', aed(cash['operating_expenses'])),
                    KeyValueRow('Net operating income', aed(cash['net_operating_income']), emphasise: true),
                    KeyValueRow('Gross yield', pct(cash['gross_yield_pct'])),
                    KeyValueRow('Net yield', pct(cash['net_yield_pct'])),
                    KeyValueRow('Monthly cash flow', aed(cash['monthly_cash_flow'])),
                  ]),
                ),
              ),
            ),
          ],
          if (d['comparable_rental_evidence'] != null) ...[
            const SectionHeader('Comparable rental evidence'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(Sp.lg),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    KeyValueRow('Median annual rent', aed(d['comparable_rental_evidence']['annual_rent'])),
                    KeyValueRow('Sample size', '${d['comparable_rental_evidence']['sample_size']} units'),
                    KeyValueRow('Latest observation', shortDate(d['comparable_rental_evidence']['latest_observation'])),
                    Text(d['comparable_rental_evidence']['method'], style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
                    SourceFootnote(d['comparable_rental_evidence']['sources'] as List),
                  ]),
                ),
              ),
            ),
          ],
          Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: OutlinedButton.icon(
              icon: const Icon(Icons.auto_awesome_outlined),
              label: const Text('Ask AI for advantages, risks and a conclusion'),
              onPressed: () => context.go(Uri(path: '/ai', queryParameters: {
                'property': id,
                'q': 'Give me a full investment analysis of this property with key advantages, potential disadvantages and an overall conclusion.',
              }).toString()),
            ),
          ),
          Disclaimer(text: '${s['method']} ${s['disclaimer']}'),
        ]);
      }),
    );
  }
}

class _ComponentCard extends StatelessWidget {
  const _ComponentCard({required this.name, required this.weight, required this.c});
  final String name;
  final String weight;
  final Map<String, dynamic> c;

  @override
  Widget build(BuildContext context) {
    final available = c['available'] == true;
    return Card(
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          leading: ScoreRing(score: available ? c['score'] as int : null, size: 40),
          title: Text(name, style: context.text.titleSmall),
          subtitle: Text(available ? 'Weight ${(double.parse(weight) * 100).round()}%' : 'Excluded: ${c['reason']}',
              style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
          childrenPadding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.lg),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          children: available
              ? [
                  for (final e in (c['inputs'] as Map<String, dynamic>).entries)
                    if (e.value != null) KeyValueRow(titleCase(e.key), e.value is List ? (e.value as List).join('; ') : '${e.value}'),
                  const SizedBox(height: Sp.sm),
                  Text('Rule: ${c['rule']}', style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
                ]
              : [],
        ),
      ),
    );
  }
}
