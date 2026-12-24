import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/responsive.dart';
import '../../core/theme.dart';
import '../../widgets/charts.dart';
import '../../widgets/common.dart';

final portfoliosProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/portfolios'));
final holdingProvider = FutureProvider.autoDispose.family<Map<String, dynamic>, String>(
    (ref, id) => ref.watch(apiProvider).get<Map<String, dynamic>>('/portfolios/holdings/$id/performance'));

/// Screen 19 – Portfolio dashboard.
class PortfolioScreen extends ConsumerStatefulWidget {
  const PortfolioScreen({super.key});
  @override
  ConsumerState<PortfolioScreen> createState() => _PortfolioScreenState();
}

class _PortfolioScreenState extends ConsumerState<PortfolioScreen> {
  int _index = 0;

  Future<void> _create() async {
    final c = TextEditingController();
    final name = await showDialog<String>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('New portfolio'),
        content: TextField(controller: c, autofocus: true, maxLength: 120, decoration: const InputDecoration(hintText: 'e.g. Dubai rentals')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, c.text.trim()), child: const Text('Create')),
        ],
      ),
    );
    if (name == null || name.isEmpty || !mounted) return;
    await runAction(context, () => ref.read(apiProvider).post('/portfolios', {'name': name}));
    ref.invalidate(portfoliosProvider);
  }

  @override
  Widget build(BuildContext context) {
    final v = ref.watch(portfoliosProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Portfolio'),
        actions: [IconButton(tooltip: 'New portfolio', icon: const Icon(Icons.create_new_folder_outlined), onPressed: _create)],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(portfoliosProvider.future),
        child: AsyncView(v, onRetry: () => ref.invalidate(portfoliosProvider), data: (list) {
          if (list.isEmpty) {
            return EmptyState(
              icon: Icons.pie_chart_outline_rounded,
              title: 'Track the properties you own',
              message: 'Record purchase details, rent and expenses to see your cash flow and performance.',
              action: 'Create portfolio',
              onAction: _create,
            );
          }
          final i = _index.clamp(0, list.length - 1);
          final p = list[i] as Map<String, dynamic>;
          return ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
            if (list.length > 1)
              SizedBox(
                height: 44,
                child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: Sp.lg), children: [
                  for (var j = 0; j < list.length; j++)
                    Padding(
                      padding: const EdgeInsets.only(right: Sp.sm),
                      child: ChoiceChip(label: Text(list[j]['name']), selected: j == i, onSelected: (_) => setState(() => _index = j)),
                    ),
                ]),
              ),
            _Summary(p),
            SectionHeader('Holdings', action: 'Add property', onAction: () async {
              await context.push('/portfolio/${p['id']}/add');
              ref.invalidate(portfoliosProvider);
            }),
            if ((p['holdings'] as List).isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: Sp.lg),
                child: Card(child: EmptyState(icon: Icons.add_home_outlined, title: 'No properties yet', message: 'Add your first property to start tracking.')),
              ),
            for (final h in (p['holdings'] as List).cast<Map<String, dynamic>>())
              Padding(
                padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.sm),
                child: Card(
                  child: ListTile(
                    contentPadding: const EdgeInsets.symmetric(horizontal: Sp.lg, vertical: Sp.sm),
                    title: Text(h['name'], style: context.text.titleSmall),
                    subtitle: Text('${h['location']} · ${h['ownership_pct']}% owned'),
                    trailing: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
                      Text(aed(h['recorded']['annual_cash_flow']), style: context.text.titleSmall),
                      Text('cash flow / yr', style: context.text.labelSmall!.copyWith(color: context.aq.textMuted)),
                    ]),
                    onTap: () async {
                      await context.push('/holding/${h['id']}');
                      ref.invalidate(portfoliosProvider);
                    },
                  ),
                ),
              ),
            Padding(
              padding: const EdgeInsets.all(Sp.lg),
              child: OutlinedButton.icon(
                icon: const Icon(Icons.download_outlined),
                label: const Text('Download report (CSV)'),
                onPressed: () async {
                  final csv = await runAction(context, () => ref.read(apiProvider).get<String>('/portfolios/${p['id']}/report'));
                  if (csv == null) return;
                  await Clipboard.setData(ClipboardData(text: csv));
                  if (context.mounted) showMessage(context, 'Report copied as CSV');
                },
              ),
            ),
          ]);
        }),
      ),
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary(this.p);
  final Map<String, dynamic> p;

  @override
  Widget build(BuildContext context) {
    final r = p['recorded'] as Map<String, dynamic>;
    final e = p['estimated'] as Map<String, dynamic>;
    return Padding(
      padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.sm, Sp.lg, 0),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(Sp.lg),
          decoration: BoxDecoration(color: AqColors.navy, borderRadius: BorderRadius.circular(12)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Estimated portfolio value', style: context.text.labelMedium!.copyWith(color: Colors.white70)),
            const SizedBox(height: 4),
            Text(e['portfolio_value'] == null ? 'Add a valuation' : aed(e['portfolio_value']),
                style: context.text.headlineMedium!.copyWith(color: Colors.white)),
            if ((e['holdings_without_valuation'] as num) > 0)
              Text('${e['holdings_without_valuation']} holding(s) without a valuation are excluded',
                  style: context.text.bodySmall!.copyWith(color: Colors.white60)),
            const SizedBox(height: Sp.md),
            Row(children: [
              const Pill('Estimate', color: AqColors.gold),
              const SizedBox(width: Sp.sm),
              if (p['performance']['cash_on_cash_pct'] != null)
                Text('Cash-on-cash ${pct(p['performance']['cash_on_cash_pct'])}', style: context.text.labelMedium!.copyWith(color: Colors.white)),
            ]),
          ]),
        ),
        const SizedBox(height: Sp.md),
        Row(children: [
          Text('Recorded amounts', style: context.text.titleSmall),
          const SizedBox(width: Sp.sm),
          Pill('Actual', color: context.aq.positive),
        ]),
        const SizedBox(height: Sp.sm),
        TileGrid(
          columns: context.screenWidth >= 900 ? 4 : 2,
          children: [
            MetricTile(label: 'Total acquisition value', value: aed(r['acquisition_value'], compact: true)),
            MetricTile(label: 'Capital invested', value: aed(r['capital_invested'], compact: true)),
            MetricTile(label: 'Annual rental income', value: aed(r['annual_rent'], compact: true)),
            MetricTile(label: 'Annual expenses', value: aed(r['annual_expenses'], compact: true)),
            MetricTile(label: 'Net operating income', value: aed(r['net_operating_income'], compact: true)),
            MetricTile(label: 'Annual cash flow', value: aed(r['annual_cash_flow'], compact: true)),
          ],
        ),
      ]),
    );
  }
}

/// Screen 20 – Add property.
class AddHoldingScreen extends ConsumerStatefulWidget {
  const AddHoldingScreen({super.key, required this.portfolioId});
  final String portfolioId;
  @override
  ConsumerState<AddHoldingScreen> createState() => _AddHoldingScreenState();
}

class _AddHoldingScreenState extends ConsumerState<AddHoldingScreen> {
  final _form = GlobalKey<FormState>();
  final _c = {
    for (final k in ['name', 'location', 'purchase_price', 'ownership_pct', 'acquisition_costs', 'annual_rent', 'mortgage_amount',
      'mortgage_rate_pct', 'mortgage_years', 'annual_service_charges', 'annual_other_expenses'])
      k: TextEditingController(text: k == 'ownership_pct' ? '100' : ''),
  };
  DateTime? _date;
  bool _busy = false;

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  Widget _num(String key, String label, {String suffix = 'AED', bool required = false}) => Padding(
        padding: const EdgeInsets.only(bottom: Sp.md),
        child: TextFormField(
          controller: _c[key],
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
          decoration: InputDecoration(labelText: label, suffixText: suffix),
          validator: (v) {
            if ((v == null || v.isEmpty)) return required ? 'Required' : null;
            if (num.tryParse(v) == null) return 'Enter a number';
            if (key == 'ownership_pct' && (num.parse(v) <= 0 || num.parse(v) > 100)) return 'Between 0 and 100';
            return null;
          },
        ),
      );

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    if (_date == null) {
      showMessage(context, 'Select the purchase date', error: true);
      return;
    }
    num n(String k) => num.tryParse(_c[k]!.text) ?? 0;
    setState(() => _busy = true);
    final ok = await runAction(context, () => ref.read(apiProvider).post('/portfolios/${widget.portfolioId}/holdings', {
          'name': _c['name']!.text.trim(),
          'location': _c['location']!.text.trim(),
          'purchase_price': n('purchase_price'),
          'purchase_date': _date!.toIso8601String().substring(0, 10),
          'ownership_pct': n('ownership_pct'),
          'acquisition_costs': n('acquisition_costs'),
          'annual_rent': n('annual_rent'),
          'mortgage_amount': n('mortgage_amount'),
          'mortgage_rate_pct': n('mortgage_rate_pct'),
          'mortgage_years': n('mortgage_years').round(),
          'annual_service_charges': n('annual_service_charges'),
          'annual_other_expenses': n('annual_other_expenses'),
        }), success: 'Property added');
    if (!mounted) return;
    setState(() => _busy = false);
    if (ok != null) context.pop();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Add property')),
        body: Form(
          key: _form,
          child: ListView(padding: const EdgeInsets.all(Sp.lg), children: [
            TextFormField(controller: _c['name'], decoration: const InputDecoration(labelText: 'Property name'),
                validator: (v) => (v?.trim().isEmpty ?? true) ? 'Required' : null),
            const SizedBox(height: Sp.md),
            TextFormField(controller: _c['location'], decoration: const InputDecoration(labelText: 'Location'),
                validator: (v) => (v?.trim().isEmpty ?? true) ? 'Required' : null),
            const SizedBox(height: Sp.md),
            _num('purchase_price', 'Purchase price', required: true),
            InkWell(
              onTap: () async {
                final d = await showDatePicker(context: context, firstDate: DateTime(1990), lastDate: DateTime.now(), initialDate: _date ?? DateTime.now());
                if (d != null) setState(() => _date = d);
              },
              child: InputDecorator(
                decoration: const InputDecoration(labelText: 'Purchase date', suffixIcon: Icon(Icons.calendar_today_outlined)),
                child: Text(_date == null ? 'Select date' : shortDate(_date!.toIso8601String())),
              ),
            ),
            const SizedBox(height: Sp.md),
            _num('ownership_pct', 'Ownership', suffix: '%', required: true),
            _num('acquisition_costs', 'Acquisition expenses'),
            Text('Income & expenses', style: context.text.titleSmall),
            const SizedBox(height: Sp.sm),
            _num('annual_rent', 'Annual rental income'),
            _num('annual_service_charges', 'Annual service charges'),
            _num('annual_other_expenses', 'Other annual expenses'),
            Text('Mortgage (optional)', style: context.text.titleSmall),
            const SizedBox(height: Sp.sm),
            _num('mortgage_amount', 'Mortgage amount'),
            _num('mortgage_rate_pct', 'Interest rate', suffix: '%'),
            _num('mortgage_years', 'Tenure', suffix: 'years'),
            const SizedBox(height: Sp.md),
            FilledButton(onPressed: _busy ? null : _save, child: const Text('Save property')),
          ]),
        ),
      );
}

/// Screen 21 – Property performance.
class HoldingPerformanceScreen extends ConsumerWidget {
  const HoldingPerformanceScreen({super.key, required this.id});
  final String id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = ref.watch(holdingProvider(id));
    return Scaffold(
      appBar: AppBar(
        title: Text(v.value?['holding']?['name'] ?? 'Performance'),
        actions: [
          IconButton(
            tooltip: 'Delete holding',
            icon: const Icon(Icons.delete_outline_rounded),
            onPressed: () async {
              final yes = await showDialog<bool>(
                context: context,
                builder: (_) => AlertDialog(
                  title: const Text('Delete this property?'),
                  content: const Text('Its cash flows and valuations will also be deleted.'),
                  actions: [
                    TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
                    FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
                  ],
                ),
              );
              if (yes != true || !context.mounted) return;
              final ok = await runAction(context, () async {
                await ref.read(apiProvider).delete('/portfolios/holdings/$id');
                return true;
              });
              if (ok == true && context.mounted) context.pop();
            },
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        icon: const Icon(Icons.add_rounded),
        label: const Text('Record'),
        onPressed: () async {
          final changed = await showModalBottomSheet<bool>(
            context: context,
            isScrollControlled: true,
            builder: (_) => _RecordSheet(holdingId: id),
          );
          if (changed == true) ref.invalidate(holdingProvider(id));
        },
      ),
      body: AsyncView(v, onRetry: () => ref.invalidate(holdingProvider(id)), data: (d) {
        final h = d['holding'] as Map<String, dynamic>;
        final monthly = (d['monthly_cash_flow'] as List).cast<Map<String, dynamic>>();
        final vals = (d['valuation_history'] as List).cast<Map<String, dynamic>>();
        final t = context.aq;
        return ListView(padding: const EdgeInsets.only(bottom: 96), children: [
          Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(Sp.lg),
                child: Column(children: [
                  KeyValueRow('Purchase date', shortDate(h['purchase_date'])),
                  KeyValueRow('Acquisition value (your share)', aed(h['recorded']['acquisition_value']), trailing: Pill('Actual', color: t.positive)),
                  KeyValueRow('Capital invested', aed(h['recorded']['capital_invested'])),
                  KeyValueRow('Annual cash flow', aed(h['recorded']['annual_cash_flow'])),
                  KeyValueRow('Estimated value', h['estimated']['current_value'] == null ? 'No valuation' : aed(h['estimated']['current_value']),
                      trailing: const Pill('Estimate', color: AqColors.gold)),
                  if (h['estimated']['unrealised_gain'] != null) KeyValueRow('Unrealised gain (est.)', aed(h['estimated']['unrealised_gain'])),
                ]),
              ),
            ),
          ),
          if (monthly.isNotEmpty) ...[
            const SectionHeader('Income & expense history', subtitle: 'Recorded actuals by month'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(Sp.lg),
                  child: Column(children: [
                    GroupedBars(labels: [for (final m in monthly.take(12)) monthLabel('${m['month']}-01')], groups: [
                      SeriesBars('Income', [for (final m in monthly.take(12)) toNum(m['income'])!.toDouble()], t.positive),
                      SeriesBars('Expenses', [for (final m in monthly.take(12)) toNum(m['expense'])!.toDouble()], t.negative),
                    ]),
                    const SizedBox(height: Sp.sm),
                    Legend([('Income', t.positive), ('Expenses', t.negative)]),
                  ]),
                ),
              ),
            ),
          ],
          if (vals.length >= 2) ...[
            const SectionHeader('Estimated valuation history'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(Sp.sm, Sp.lg, Sp.lg, Sp.sm),
                  child: TrendChart(series: [
                    SeriesData('Valuation', [for (final v in vals) (period: v['valued_on'] as String, value: toNum(v['value'])!.toDouble())], AqColors.gold),
                  ]),
                ),
              ),
            ),
          ],
          const SectionHeader('Ledger'),
          if ((d['cash_flows'] as List).isEmpty && vals.isEmpty)
            const EmptyState(icon: Icons.receipt_long_outlined, title: 'Nothing recorded yet', message: 'Tap Record to add rent received, expenses or a valuation.'),
          for (final c in (d['cash_flows'] as List))
            ListTile(
              leading: Icon(c['kind'] == 'income' ? Icons.south_west_rounded : Icons.north_east_rounded,
                  color: c['kind'] == 'income' ? t.positive : t.negative),
              title: Text(titleCase(c['category'])),
              subtitle: Text([shortDate(c['occurred_on']), if (c['note'] != null) c['note']].join(' · ')),
              trailing: Text('${c['kind'] == 'income' ? '+' : '−'}${aed(c['amount'])}', style: context.text.titleSmall),
            ),
          for (final v in vals.reversed)
            ListTile(
              leading: const Icon(Icons.price_check_rounded, color: AqColors.gold),
              title: Text(v['basis'] == 'formal_valuation' ? 'Formal valuation' : 'Your estimate'),
              subtitle: Text(shortDate(v['valued_on'])),
              trailing: Text(aed(v['value']), style: context.text.titleSmall),
            ),
        ]);
      }),
    );
  }
}

class _RecordSheet extends ConsumerStatefulWidget {
  const _RecordSheet({required this.holdingId});
  final String holdingId;
  @override
  ConsumerState<_RecordSheet> createState() => _RecordSheetState();
}

class _RecordSheetState extends ConsumerState<_RecordSheet> {
  String _type = 'income';
  String _category = 'rent';
  final _amount = TextEditingController(), _note = TextEditingController();
  DateTime _date = DateTime.now();
  bool _formal = false;

  static const _cats = {
    'income': ['rent', 'deposit', 'other_income'],
    'expense': ['service_charge', 'maintenance', 'management_fee', 'mortgage', 'insurance', 'other_expense'],
  };

  @override
  void dispose() {
    _amount.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final amt = num.tryParse(_amount.text);
    if (amt == null || amt <= 0) {
      showMessage(context, 'Enter an amount', error: true);
      return;
    }
    final api = ref.read(apiProvider);
    final day = _date.toIso8601String().substring(0, 10);
    final ok = await runAction(context, () => _type == 'valuation'
        ? api.post('/portfolios/holdings/${widget.holdingId}/valuations',
            {'value': amt, 'valued_on': day, 'basis': _formal ? 'formal_valuation' : 'user_estimate'})
        : api.post('/portfolios/holdings/${widget.holdingId}/cash-flows', {
            'kind': _type, 'category': _category, 'amount': amt, 'occurred_on': day,
            if (_note.text.trim().isNotEmpty) 'note': _note.text.trim(),
          }));
    if (ok != null && mounted) Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) => Padding(
        padding: EdgeInsets.fromLTRB(Sp.xl, 0, Sp.xl, Sp.xl + MediaQuery.viewInsetsOf(context).bottom),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'income', label: SegLabel('Income')),
              ButtonSegment(value: 'expense', label: SegLabel('Expense')),
              ButtonSegment(value: 'valuation', label: SegLabel('Valuation')),
            ],
            selected: {_type},
            onSelectionChanged: (s) => setState(() {
              _type = s.first;
              if (_type != 'valuation') _category = _cats[_type]!.first;
            }),
          ),
          const SizedBox(height: Sp.md),
          if (_type != 'valuation')
            DropdownButtonFormField<String>(
              initialValue: _category,
              decoration: const InputDecoration(labelText: 'Category'),
              items: [for (final c in _cats[_type]!) DropdownMenuItem(value: c, child: Text(titleCase(c)))],
              onChanged: (v) => setState(() => _category = v!),
            ),
          if (_type == 'valuation')
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Formal valuation report'),
              subtitle: const Text('Off = your own estimate'),
              value: _formal,
              onChanged: (v) => setState(() => _formal = v),
            ),
          const SizedBox(height: Sp.md),
          TextField(controller: _amount, keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: const InputDecoration(labelText: 'Amount', suffixText: 'AED')),
          const SizedBox(height: Sp.md),
          OutlinedButton.icon(
            icon: const Icon(Icons.calendar_today_outlined, size: 18),
            label: Text(shortDate(_date.toIso8601String())),
            onPressed: () async {
              final d = await showDatePicker(context: context, firstDate: DateTime(1990), lastDate: DateTime.now(), initialDate: _date);
              if (d != null) setState(() => _date = d);
            },
          ),
          if (_type != 'valuation') ...[
            const SizedBox(height: Sp.md),
            TextField(controller: _note, maxLength: 300, decoration: const InputDecoration(labelText: 'Note (optional)')),
          ],
          const SizedBox(height: Sp.md),
          FilledButton(onPressed: _save, child: const Text('Save')),
        ]),
      );
}
