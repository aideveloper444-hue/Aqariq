import 'dart:async';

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

final entitlementsProvider = FutureProvider.autoDispose(
  (ref) => ref.watch(apiProvider).get<Map<String, dynamic>>('/me/entitlements'),
);

class _Field {
  const _Field(this.key, this.label, this.def, {this.suffix = 'AED', this.advanced = false, this.integer = false});
  final String key, label, suffix;
  final num def;
  final bool advanced, integer;
}

const _purchase = [
  _Field('purchase_price', 'Property purchase price', 1500000),
  _Field('acquisition_charges_pct', 'Acquisition charges (e.g. DLD fee)', 4, suffix: '%'),
  _Field('other_acquisition_costs', 'Other acquisition costs', 5000),
  _Field('agency_commission_pct', 'Agency commission', 2, suffix: '%'),
];
const _financing = [
  _Field('mortgage_amount', 'Mortgage amount', 0, advanced: true),
  _Field('interest_rate_pct', 'Interest rate', 4.5, suffix: '%', advanced: true),
  _Field('mortgage_years', 'Mortgage tenure', 25, suffix: 'years', advanced: true, integer: true),
];
const _income = [
  _Field('expected_annual_rent', 'Expected annual rent', 100000),
  _Field('vacancy_pct', 'Vacancy allowance', 5, suffix: '%'),
];
const _expenses = [
  _Field('service_charges_annual', 'Service charges (annual)', 15000),
  _Field('maintenance_annual', 'Maintenance (annual)', 0, advanced: true),
  _Field('management_fee_pct', 'Management fees (% of rent)', 0, suffix: '%', advanced: true),
  _Field('other_expenses_annual', 'Other expenses (annual)', 0, advanced: true),
];
const _projection = [
  _Field('holding_years', 'Holding period', 5, suffix: 'years', advanced: true, integer: true),
  _Field('annual_appreciation_pct', 'Annual appreciation (assumption)', 0, suffix: '%', advanced: true),
  _Field('annual_rent_growth_pct', 'Annual rent growth (assumption)', 0, suffix: '%', advanced: true),
];

class CalculatorScreen extends ConsumerStatefulWidget {
  const CalculatorScreen({super.key, this.params = const {}});
  final Map<String, String> params;
  @override
  ConsumerState<CalculatorScreen> createState() => _CalculatorScreenState();
}

class _CalculatorScreenState extends ConsumerState<CalculatorScreen> {
  final _ctrls = <String, TextEditingController>{};
  final _overrides = <String, Map<String, num>>{'conservative': {}, 'base': {}, 'optimistic': {}};
  Map<String, dynamic>? _result;
  ApiException? _error;
  bool _loading = false;
  String _scenario = 'base';
  Timer? _debounce;

  static const _all = [..._purchase, ..._financing, ..._income, ..._expenses, ..._projection];

  @override
  void initState() {
    super.initState();
    for (final f in _all) {
      _ctrls[f.key] = TextEditingController(text: _fmt(f.def));
    }
    final p = widget.params;
    if (p['price'] != null) _ctrls['purchase_price']!.text = _fmt(toNum(p['price']) ?? 0);
    if (p['rent'] != null) _ctrls['expected_annual_rent']!.text = _fmt(toNum(p['rent']) ?? 0);
    if (p['service'] != null) _ctrls['service_charges_annual']!.text = _fmt(toNum(p['service']) ?? 0);
    _calculate();
  }

  static String _fmt(num v) => v == v.roundToDouble() ? v.round().toString() : v.toString();

  @override
  void dispose() {
    _debounce?.cancel();
    for (final c in _ctrls.values) {
      c.dispose();
    }
    super.dispose();
  }

  bool get _advanced => ref.read(entitlementsProvider).value?['limits']?['advanced_calculator'] == true;

  Map<String, num> _inputs() {
    final out = <String, num>{};
    for (final f in _all) {
      if (f.advanced && !_advanced) continue;
      final v = num.tryParse(_ctrls[f.key]!.text.replaceAll(',', ''));
      if (v != null) out[f.key] = f.integer ? v.round() : v;
    }
    return out;
  }

  void _schedule() {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 450), _calculate);
  }

  Future<void> _calculate({String? saveAs}) async {
    setState(() => _loading = true);
    try {
      final r = await ref.read(apiProvider).post<Map<String, dynamic>>('/calculator', {
        'inputs': _inputs(),
        'include_scenarios': true,
        if (_advanced && _overrides.values.any((m) => m.isNotEmpty)) 'scenario_overrides': _overrides,
        if (widget.params['property'] != null) 'property_id': widget.params['property'],
        'save_as': ?saveAs,
      });
      if (mounted) {
        setState(() {
          _result = r;
          _error = null;
        });
      }
      if (saveAs != null && mounted) showMessage(context, 'Calculation saved');
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.watch(entitlementsProvider); // rebuild once plan is known
    return Scaffold(
      appBar: AppBar(
        title: const Text('Investment calculator'),
        actions: [
          IconButton(
            tooltip: 'Save calculation',
            icon: const Icon(Icons.save_outlined),
            onPressed: () async {
              final name = await _askName(context);
              if (name != null) _calculate(saveAs: name);
            },
          ),
        ],
      ),
      body: LayoutBuilder(builder: (context, c) {
        final wide = c.maxWidth > 900;
        final form = _form();
        final results = _results();
        return wide
            ? Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                SizedBox(width: 400, child: form),
                const VerticalDivider(width: 1),
                Expanded(child: results),
              ])
            : ListView(children: [results, const Divider(height: Sp.xxl), form]);
      }),
    );
  }

  Widget _form() {
    Widget group(String title, List<_Field> fields) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.lg, Sp.lg, Sp.sm),
            child: Text(title, style: context.text.titleSmall),
          ),
          for (final f in fields)
            Padding(
              padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.sm),
              child: TextField(
                controller: _ctrls[f.key],
                enabled: !f.advanced || _advanced,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
                onChanged: (_) => _schedule(),
                decoration: InputDecoration(
                  labelText: f.label,
                  suffixText: f.suffix,
                  suffixIcon: f.advanced && !_advanced
                      ? IconButton(
                          tooltip: 'Premium',
                          icon: Icon(Icons.lock_outline_rounded, color: context.aq.premium, size: 18),
                          onPressed: () => showModalBottomSheet(context: context,
                              builder: (_) => const UpgradeSheet(message: 'Mortgage, projections and scenario editing require Premium.')),
                        )
                      : null,
                ),
              ),
            ),
        ]);
    return ListView(
      shrinkWrap: true,
      physics: MediaQuery.sizeOf(context).width > 900 ? null : const NeverScrollableScrollPhysics(),
      children: [
        group('Purchase', _purchase),
        group('Financing', _financing),
        group('Rental income', _income),
        group('Operating expenses', _expenses),
        group('Projection assumptions', _projection),
        if (_advanced) _scenarioEditor(),
        const Disclaimer(text: 'All figures are calculated by the Aqariq financial engine, not by AI. Estimates only.'),
      ],
    );
  }

  Widget _scenarioEditor() => Padding(
        padding: const EdgeInsets.all(Sp.lg),
        child: Card(
          child: Theme(
            data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
            child: ExpansionTile(
              title: const Text('Edit scenario assumptions'),
              subtitle: const Text('Override rent, vacancy or appreciation per scenario'),
              childrenPadding: const EdgeInsets.all(Sp.lg),
              children: [
                for (final s in ['conservative', 'base', 'optimistic'])
                  Padding(
                    padding: const EdgeInsets.only(bottom: Sp.md),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(titleCase(s), style: context.text.labelLarge),
                      const SizedBox(height: Sp.xs),
                      Row(children: [
                        for (final (k, label) in [('expected_annual_rent', 'Rent'), ('vacancy_pct', 'Vacancy %'), ('annual_appreciation_pct', 'Apprec. %')])
                          Expanded(
                            child: Padding(
                              padding: const EdgeInsets.only(right: Sp.xs),
                              child: TextField(
                                keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
                                decoration: InputDecoration(labelText: label, isDense: true),
                                onChanged: (v) {
                                  final n = num.tryParse(v);
                                  n == null ? _overrides[s]!.remove(k) : _overrides[s]![k] = n;
                                  _schedule();
                                },
                              ),
                            ),
                          ),
                      ]),
                    ]),
                  ),
              ],
            ),
          ),
        ),
      );

  Widget _results() {
    if (_error != null && _result == null) return ErrorState(_error!, onRetry: _calculate);
    if (_result == null) return const LoadingList(count: 3, height: 80);
    final scen = (_result!['scenarios'] as Map<String, dynamic>);
    final r = (scen[_scenario]?['result'] ?? _result!['result']) as Map<String, dynamic>;
    final proj = (r['projections'] as List).cast<Map<String, dynamic>>();
    final t = context.aq;
    return Padding(
      padding: const EdgeInsets.all(Sp.lg),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (_error != null)
          Padding(
            padding: const EdgeInsets.only(bottom: Sp.md),
            child: Text(_error!.message, style: context.text.bodySmall!.copyWith(color: t.negative)),
          ),
        Row(children: [
          Expanded(
            child: SegmentedButton<String>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: 'conservative', label: SegLabel('Conservative')),
                ButtonSegment(value: 'base', label: SegLabel('Base')),
                ButtonSegment(value: 'optimistic', label: SegLabel('Optimistic')),
              ],
              selected: {_scenario},
              onSelectionChanged: (s) => setState(() => _scenario = s.first),
            ),
          ),
          if (_loading) const Padding(padding: EdgeInsets.only(left: Sp.sm), child: SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))),
        ]),
        const SizedBox(height: Sp.md),
        TileGrid(
          columns: MediaQuery.sizeOf(context).width > 600 ? 3 : 2,
          children: [
            MetricTile(label: 'Monthly cash flow', value: aed(r['monthly_cash_flow'])),
            MetricTile(label: 'Net rental yield', value: pct(r['net_rental_yield_pct'])),
            MetricTile(label: 'Gross rental yield', value: pct(r['gross_rental_yield_pct'])),
            MetricTile(label: 'Cash-on-cash return', value: pct(r['cash_on_cash_return_pct'])),
            MetricTile(label: 'ROI (${proj.length} yrs)', value: pct(r['roi_pct'])),
            MetricTile(label: 'Initial capital required', value: aed(r['initial_capital'], compact: true)),
          ],
        ),
        const SizedBox(height: Sp.md),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: Column(children: [
              KeyValueRow('Total purchase cost', aed(r['total_purchase_cost'])),
              KeyValueRow('Monthly mortgage payment', aed(r['monthly_mortgage_payment'])),
              KeyValueRow('Annual gross rent', aed(r['annual_gross_rent'])),
              KeyValueRow('Effective rental income', aed(r['effective_rental_income'])),
              KeyValueRow('Operating expenses', aed(r['operating_expenses'])),
              KeyValueRow('Net operating income', aed(r['net_operating_income']), emphasise: true),
              KeyValueRow('Annual cash flow', aed(r['annual_cash_flow'])),
            ]),
          ),
        ),
        for (final w in (r['warnings'] as List))
          Padding(
            padding: const EdgeInsets.only(top: Sp.sm),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Icon(Icons.info_outline_rounded, size: 16, color: t.premium),
              const SizedBox(width: 6),
              Expanded(child: Text(w, style: context.text.bodySmall)),
            ]),
          ),
        if (proj.length > 1) ...[
          const SizedBox(height: Sp.lg),
          Text('Income versus expenses', style: context.text.titleSmall),
          const SizedBox(height: Sp.sm),
          GroupedBars(labels: [for (final y in proj) 'Y${y['year']}'], groups: [
            SeriesBars('Effective rent', [for (final y in proj) toNum(y['effective_rent'])!.toDouble()], t.positive),
            SeriesBars('Expenses + debt', [for (final y in proj) (toNum(y['operating_expenses'])! + toNum(y['debt_service'])!).toDouble()], t.negative),
          ]),
          const SizedBox(height: Sp.sm),
          Legend([('Effective rent', t.positive), ('Expenses + debt service', t.negative)]),
          const SizedBox(height: Sp.lg),
          Text('Annual cash flow', style: context.text.titleSmall),
          const SizedBox(height: Sp.sm),
          GroupedBars(labels: [for (final y in proj) 'Y${y['year']}'], groups: [
            SeriesBars('Cash flow', [for (final y in proj) toNum(y['cash_flow'])!.toDouble()], t.accent),
          ]),
          const SizedBox(height: Sp.lg),
          Text('Investment value over time', style: context.text.titleSmall),
          const SizedBox(height: Sp.sm),
          GroupedBars(labels: [for (final y in proj) 'Y${y['year']}'], groups: [
            SeriesBars('Equity', [for (final y in proj) toNum(y['equity'])!.toDouble()], t.premium),
            SeriesBars('Cumulative cash flow', [for (final y in proj) toNum(y['cumulative_cash_flow'])!.toDouble()], t.accent),
          ]),
          const SizedBox(height: Sp.sm),
          Legend([('Equity (value − loan)', t.premium), ('Cumulative cash flow', t.accent)]),
          if (proj.any((y) => (toNum(y['debt_service']) ?? 0) > 0)) ...[
            const SizedBox(height: Sp.lg),
            Text('Mortgage repayment', style: context.text.titleSmall),
            const SizedBox(height: Sp.sm),
            GroupedBars(labels: [for (final y in proj) 'Y${y['year']}'], groups: [
              SeriesBars('Interest', [for (final y in proj) toNum(y['interest_paid'])!.toDouble()], t.negative),
              SeriesBars('Principal', [for (final y in proj) toNum(y['principal_paid'])!.toDouble()], t.positive),
            ]),
            const SizedBox(height: Sp.sm),
            Legend([('Interest', t.negative), ('Principal', t.positive)]),
          ],
        ] else if (!_advanced)
          Padding(
            padding: const EdgeInsets.only(top: Sp.lg),
            child: OutlinedButton.icon(
              icon: Icon(Icons.workspace_premium_outlined, color: t.premium),
              label: const Text('Unlock mortgage, projections and charts'),
              onPressed: () => context.push('/plans'),
            ),
          ),
        const SizedBox(height: Sp.lg),
        Theme(
          data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
          child: ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: Text('How these are calculated', style: context.text.labelLarge),
            children: [
              for (final e in (_result!['formulas'] as Map<String, dynamic>).entries)
                Padding(
                  padding: const EdgeInsets.only(bottom: Sp.sm),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(titleCase(e.key), style: context.text.labelMedium),
                    Text(e.value, style: context.text.bodySmall!.copyWith(color: t.textMuted)),
                  ]),
                ),
            ],
          ),
        ),
      ]),
    );
  }
}

Future<String?> _askName(BuildContext context) {
  final c = TextEditingController();
  return showDialog<String>(
    context: context,
    builder: (_) => AlertDialog(
      title: const Text('Save calculation'),
      content: TextField(controller: c, autofocus: true, maxLength: 120, decoration: const InputDecoration(hintText: 'Name')),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(context, c.text.trim().isEmpty ? null : c.text.trim()), child: const Text('Save')),
      ],
    ),
  );
}

