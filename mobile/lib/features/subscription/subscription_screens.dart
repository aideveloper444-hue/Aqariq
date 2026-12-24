import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/format.dart';
import '../../core/responsive.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import '../calculator/calculator_screen.dart' show entitlementsProvider;

final _plansProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/plans'));
final subscriptionProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<Map<String, dynamic>>('/subscription'));

/// Screen 29 – Subscription plans. Prices come from the admin-configured plan table.
class PlansScreen extends ConsumerWidget {
  const PlansScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final plans = ref.watch(_plansProvider);
    final sub = ref.watch(subscriptionProvider).value;
    final current = sub?['plan']?['code'] ?? 'free';
    return Scaffold(
      appBar: AppBar(title: const Text('Plans')),
      body: AsyncView(plans, onRetry: () => ref.invalidate(_plansProvider), data: (list) => ListView(
            padding: const EdgeInsets.all(Sp.lg),
            children: [
              Text('Invest Smarter. Grow Wealthier.', style: context.text.headlineSmall),
              const SizedBox(height: Sp.xs),
              Text('Choose the research depth that fits your strategy. Cancel anytime.',
                  style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
              const SizedBox(height: Sp.lg),
              // Plans side by side on wide screens, stacked on phones.
              ResponsiveGrid(minTileWidth: 300, maxColumns: 3, spacing: Sp.md, runSpacing: Sp.md, children: [
                for (final p in list.cast<Map<String, dynamic>>()) _PlanCard(p, current: current == p['code']),
              ]),
              const SizedBox(height: Sp.md),
              const Disclaimer(text: 'Prices include applicable taxes where required. Subscriptions renew monthly until cancelled.'),
            ],
          )),
    );
  }
}

class _PlanCard extends ConsumerWidget {
  const _PlanCard(this.p, {required this.current});
  final Map<String, dynamic> p;
  final bool current;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final featured = p['code'] == 'premium';
    final t = context.aq;
    return Card(
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: featured ? t.premium : t.line, width: featured ? 1.5 : 1),
      ),
      child: Padding(
        padding: const EdgeInsets.all(Sp.lg),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Text(p['name'], style: context.text.titleLarge),
            const SizedBox(width: Sp.sm),
            if (featured) Pill('Most popular', color: t.premium),
            const Spacer(),
            if (current) Pill('Current plan', color: t.positive),
          ]),
          const SizedBox(height: Sp.sm),
          Text.rich(TextSpan(children: [
            TextSpan(text: toNum(p['price_monthly']) == 0 ? 'Free' : '${p['currency']} ${toNum(p['price_monthly'])!.toStringAsFixed(0)}',
                style: context.text.headlineMedium),
            if (toNum(p['price_monthly']) != 0) TextSpan(text: ' / month', style: context.text.bodyMedium!.copyWith(color: t.textMuted)),
          ])),
          const SizedBox(height: Sp.md),
          for (final f in (p['features'] as List))
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Icon(Icons.check_rounded, size: 18, color: t.positive),
                const SizedBox(width: Sp.sm),
                Expanded(child: Text(f, style: context.text.bodyMedium)),
              ]),
            ),
          const SizedBox(height: Sp.md),
          SizedBox(
            width: double.infinity,
            child: current
                ? OutlinedButton(onPressed: () => context.push('/subscription'), child: const Text('Manage'))
                : FilledButton(
                    onPressed: () async {
                      final ok = await runAction(context,
                          () => ref.read(apiProvider).post('/subscription/checkout', {'plan': p['code']}),
                          success: 'You\'re now on ${p['name']}');
                      if (ok != null) {
                        ref.invalidate(subscriptionProvider);
                        ref.invalidate(entitlementsProvider);
                      }
                    },
                    child: Text(toNum(p['price_monthly']) == 0 ? 'Switch to Free' : 'Choose ${p['name']}'),
                  ),
          ),
        ]),
      ),
    );
  }
}

/// Screen 30 – Subscription management.
class ManageSubscriptionScreen extends ConsumerWidget {
  const ManageSubscriptionScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = ref.watch(subscriptionProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Subscription')),
      body: AsyncView(v, onRetry: () => ref.invalidate(subscriptionProvider), data: (s) {
        final paid = s['status'] != 'free';
        return ListView(padding: const EdgeInsets.all(Sp.lg), children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(Sp.lg),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('Current plan', style: context.text.labelMedium!.copyWith(color: context.aq.textMuted)),
                Text(s['plan']?['name'] ?? 'Free', style: context.text.headlineSmall),
                const SizedBox(height: Sp.sm),
                if (paid)
                  KeyValueRow(s['cancel_at_period_end'] == true ? 'Access until' : 'Renews on', shortDate(s['current_period_end'])),
                KeyValueRow('Status', titleCase(s['status'])),
              ]),
            ),
          ),
          const SizedBox(height: Sp.md),
          Row(children: [
            Expanded(child: FilledButton(onPressed: () => context.push('/plans'), child: const Text('Change plan'))),
            if (paid) ...[
              const SizedBox(width: Sp.sm),
              Expanded(
                child: OutlinedButton(
                  onPressed: () async {
                    final resume = s['cancel_at_period_end'] == true;
                    if (!resume) {
                      final yes = await showDialog<bool>(
                        context: context,
                        builder: (_) => AlertDialog(
                          title: const Text('Cancel subscription?'),
                          content: Text('You keep access until ${shortDate(s['current_period_end'])}. You won\'t be charged again.'),
                          actions: [
                            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep plan')),
                            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Cancel plan')),
                          ],
                        ),
                      );
                      if (yes != true || !context.mounted) return;
                    }
                    await runAction(context, () => ref.read(apiProvider).post(resume ? '/subscription/resume' : '/subscription/cancel'));
                    ref.invalidate(subscriptionProvider);
                  },
                  child: Text(s['cancel_at_period_end'] == true ? 'Resume' : 'Cancel'),
                ),
              ),
            ],
          ]),
          const SectionHeader('Payment history'),
          if ((s['payments'] as List).isEmpty)
            const EmptyState(icon: Icons.receipt_long_outlined, title: 'No payments yet'),
          for (final p in (s['payments'] as List))
            Card(
              margin: const EdgeInsets.only(bottom: Sp.sm),
              child: ListTile(
                leading: const Icon(Icons.receipt_outlined),
                title: Text(p['description']),
                subtitle: Text('${shortDate(p['created_at'])} · Receipt ${p['receipt_number']}'),
                trailing: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
                  Text('${p['currency']} ${toNum(p['amount'])!.toStringAsFixed(2)}', style: context.text.titleSmall),
                  Text(titleCase(p['status']), style: context.text.labelSmall),
                ]),
              ),
            ),
        ]);
      }),
    );
  }
}
