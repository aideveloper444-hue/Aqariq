import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/theme.dart';

class LogoMark extends StatelessWidget {
  const LogoMark({super.key, this.size = 32});
  final double size;
  @override
  Widget build(BuildContext context) =>
      Image.asset('assets/brand/logo_mark.png', height: size, filterQuality: FilterQuality.medium, semanticLabel: 'Aqariq');
}

class Wordmark extends StatelessWidget {
  const Wordmark({super.key, this.size = 18});
  final double size;
  @override
  Widget build(BuildContext context) => Text.rich(
        TextSpan(children: [
          TextSpan(text: 'AQARIQ', style: TextStyle(fontWeight: FontWeight.w800, letterSpacing: 2)),
          TextSpan(
              text: ' EstateAI',
              style: TextStyle(fontWeight: FontWeight.w500, color: context.aq.premium, letterSpacing: .5)),
        ]),
        style: context.text.titleLarge!.copyWith(fontSize: size),
      );
}

class SectionHeader extends StatelessWidget {
  const SectionHeader(this.title, {super.key, this.subtitle, this.action, this.onAction});
  final String title;
  final String? subtitle;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.xl, Sp.sm, Sp.md),
        child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: context.text.titleLarge),
              if (subtitle != null) ...[
                const SizedBox(height: 2),
                Text(subtitle!, style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
              ],
            ]),
          ),
          if (action != null) TextButton(onPressed: onAction, child: Text(action!)),
        ]),
      );
}

/// A financial figure with label, optional basis label and change indicator.
class MetricTile extends StatelessWidget {
  const MetricTile({super.key, required this.label, required this.value, this.basis, this.delta, this.icon});
  final String label;
  final String value;
  final String? basis;
  final num? delta;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final t = context.aq;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(Sp.md + 2),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
          Row(children: [
            if (icon != null) ...[Icon(icon, size: 16, color: t.textMuted), const SizedBox(width: 6)],
            Expanded(
              child: Text(label,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.labelMedium!.copyWith(color: t.textMuted)),
            ),
          ]),
          const SizedBox(height: Sp.sm),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(value, style: context.text.headlineSmall!.copyWith(fontFeatures: const [FontFeature.tabularFigures()])),
          ),
          if (delta != null) ...[
            const SizedBox(height: 4),
            DeltaText(delta!),
          ],
          if (basis != null) ...[
            const SizedBox(height: 4),
            Text(basis!, style: context.text.bodySmall!.copyWith(color: t.textMuted), maxLines: 2, overflow: TextOverflow.ellipsis),
          ],
        ]),
      ),
    );
  }
}

class DeltaText extends StatelessWidget {
  const DeltaText(this.value, {super.key, this.suffix = ' 12m'});
  final num value;
  final String suffix;
  @override
  Widget build(BuildContext context) {
    final up = value >= 0;
    final c = up ? context.aq.positive : context.aq.negative;
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Icon(up ? Icons.arrow_upward_rounded : Icons.arrow_downward_rounded, size: 14, color: c),
      Text('${pct(value.abs())}$suffix', style: context.text.labelMedium!.copyWith(color: c)),
    ]);
  }
}

class Pill extends StatelessWidget {
  const Pill(this.label, {super.key, this.color, this.icon, this.solid = false});
  final String label;
  final Color? color;
  final IconData? icon;

  /// Filled background, for labels drawn on top of photos.
  final bool solid;
  @override
  Widget build(BuildContext context) {
    final c = color ?? context.aq.textMuted;
    final fg = !solid ? c : (c.computeLuminance() > 0.4 ? AqColors.navy : Colors.white);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: solid ? c : c.withValues(alpha: .12), borderRadius: BorderRadius.circular(6)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        if (icon != null) ...[Icon(icon, size: 12, color: fg), const SizedBox(width: 4)],
        Text(label, style: context.text.labelSmall!.copyWith(color: fg)),
      ]),
    );
  }
}

class VerificationBadge extends StatelessWidget {
  const VerificationBadge(this.status, {super.key});
  final String status;
  @override
  Widget build(BuildContext context) {
    final t = context.aq;
    return switch (status) {
      'verified' => Pill('Verified', color: t.positive, icon: Icons.verified_rounded),
      'pending' => Pill('Pending verification', color: t.premium, icon: Icons.schedule_rounded),
      'rejected' => Pill('Rejected', color: t.negative),
      _ => Pill('Unverified', color: t.textMuted),
    };
  }
}

class DemoBadge extends StatelessWidget {
  const DemoBadge({super.key, this.solid = false});
  final bool solid;
  @override
  Widget build(BuildContext context) => Tooltip(
        message: 'Synthetic sample data for testing. Not real market information.',
        child: Pill('Demo data', color: context.aq.negative, icon: Icons.science_outlined, solid: solid),
      );
}

class BasisLabel extends StatelessWidget {
  const BasisLabel(this.basis, {super.key});
  final String basis;
  @override
  Widget build(BuildContext context) {
    // Only figures the backend marks as verified get the green "Verified" label.
    final verified = basis == 'verified';
    return Pill(verified ? 'Verified' : titleCase(basis.split(' ').first),
        color: verified ? context.aq.positive : context.aq.accent);
  }
}

/// Lists data sources with date and scope, e.g. under a chart.
class SourceFootnote extends StatelessWidget {
  const SourceFootnote(this.sources, {super.key, this.period});
  final List sources;
  final String? period;

  @override
  Widget build(BuildContext context) {
    if (sources.isEmpty) return const SizedBox.shrink();
    final style = context.text.bodySmall!.copyWith(color: context.aq.textMuted);
    return Padding(
      padding: const EdgeInsets.only(top: Sp.sm),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        for (final s in sources.whereType<Map>())
          Padding(
            padding: const EdgeInsets.only(bottom: 2),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Icon(Icons.info_outline_rounded, size: 13, color: context.aq.textMuted),
              const SizedBox(width: 4),
              Expanded(
                child: Text(
                  [
                    'Source: ${s['name']}',
                    if (s['published'] != null) 'published ${shortDate(s['published'])}',
                    if (period != null) 'period $period',
                    if (s['scope'] != null) s['scope'],
                  ].join(' · '),
                  style: style,
                ),
              ),
              if (s['is_demo'] == true) ...[const SizedBox(width: 4), const DemoBadge()],
            ]),
          ),
      ]),
    );
  }
}

class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.icon, required this.title, this.message, this.action, this.onAction});
  final IconData icon;
  final String title;
  final String? message;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(Sp.xxl),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Container(
              padding: const EdgeInsets.all(Sp.lg),
              decoration: BoxDecoration(color: context.aq.accent.withValues(alpha: .1), shape: BoxShape.circle),
              child: Icon(icon, size: 32, color: context.aq.accent),
            ),
            const SizedBox(height: Sp.lg),
            Text(title, style: context.text.titleMedium, textAlign: TextAlign.center),
            if (message != null) ...[
              const SizedBox(height: Sp.sm),
              Text(message!, style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted), textAlign: TextAlign.center),
            ],
            if (action != null) ...[
              const SizedBox(height: Sp.lg),
              FilledButton(onPressed: onAction, child: Text(action!)),
            ],
          ]),
        ),
      );
}

class ErrorState extends StatelessWidget {
  const ErrorState(this.error, {super.key, this.onRetry});
  final Object error;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final e = error;
    if (e is ApiException && e.needsUpgrade) {
      return EmptyState(
        icon: Icons.workspace_premium_outlined,
        title: 'Available on a higher plan',
        message: e.message,
        action: 'View plans',
        onAction: () => context.push('/plans'),
      );
    }
    return EmptyState(
      icon: e is ApiException && e.isOffline ? Icons.wifi_off_rounded : Icons.error_outline_rounded,
      title: e is ApiException && e.isOffline ? 'You\'re offline' : 'Couldn\'t load this',
      message: e is ApiException ? e.message : 'Unexpected error. Please try again.',
      action: onRetry == null ? null : 'Try again',
      onAction: onRetry,
    );
  }
}

/// Shimmer-free skeleton block used for loading states.
class Skeleton extends StatelessWidget {
  const Skeleton({super.key, this.height = 16, this.width, this.radius = 8});
  final double height;
  final double? width;
  final double radius;
  @override
  Widget build(BuildContext context) => Container(
        height: height,
        width: width,
        decoration: BoxDecoration(color: context.aq.line.withValues(alpha: .7), borderRadius: BorderRadius.circular(radius)),
      );
}

class LoadingList extends StatelessWidget {
  const LoadingList({super.key, this.count = 4, this.height = 96});
  final int count;
  final double height;
  @override
  Widget build(BuildContext context) => ListView.separated(
        physics: const NeverScrollableScrollPhysics(),
        shrinkWrap: true,
        padding: const EdgeInsets.all(Sp.lg),
        itemCount: count,
        separatorBuilder: (_, _) => const SizedBox(height: Sp.md),
        itemBuilder: (_, _) => Skeleton(height: height, radius: 10),
      );
}

/// Standard AsyncValue renderer with loading/error/data states.
class AsyncView<T> extends StatelessWidget {
  const AsyncView(this.value, {super.key, required this.data, this.onRetry, this.loading});
  final AsyncValue<T> value;
  final Widget Function(T data) data;
  final VoidCallback? onRetry;
  final Widget? loading;

  @override
  Widget build(BuildContext context) => value.when(
        data: data,
        loading: () => loading ?? const LoadingList(),
        error: (e, _) => ErrorState(e, onRetry: onRetry),
        skipLoadingOnRefresh: true,
      );
}

void showMessage(BuildContext context, String text, {bool error = false}) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      content: Text(text),
      backgroundColor: error ? context.aq.negative : null,
    ));
}

/// Runs an API action, showing errors and the upgrade prompt consistently.
Future<T?> runAction<T>(BuildContext context, Future<T> Function() action, {String? success}) async {
  try {
    final r = await action();
    if (success != null && context.mounted) showMessage(context, success);
    return r;
  } on ApiException catch (e) {
    if (!context.mounted) return null;
    if (e.needsUpgrade) {
      showModalBottomSheet(context: context, builder: (_) => UpgradeSheet(message: e.message));
    } else {
      showMessage(context, e.message, error: true);
    }
    return null;
  }
}

class UpgradeSheet extends StatelessWidget {
  const UpgradeSheet({super.key, required this.message});
  final String message;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(Sp.xl, 0, Sp.xl, Sp.xl),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(Icons.workspace_premium_rounded, color: context.aq.premium, size: 32),
          const SizedBox(height: Sp.md),
          Text('Upgrade to continue', style: context.text.titleLarge),
          const SizedBox(height: Sp.sm),
          Text(message, style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
          const SizedBox(height: Sp.xl),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: () {
                Navigator.pop(context);
                context.push('/plans');
              },
              child: const Text('See plans'),
            ),
          ),
        ]),
      );
}

class Disclaimer extends StatelessWidget {
  const Disclaimer({super.key, this.text = 'Research and analytics only. Not financial advice. Estimates depend on stated assumptions.'});
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.all(Sp.lg),
        child: Text(text, style: context.text.bodySmall!.copyWith(color: context.aq.textMuted), textAlign: TextAlign.center),
      );
}

class KeyValueRow extends StatelessWidget {
  const KeyValueRow(this.label, this.value, {super.key, this.trailing, this.emphasise = false});
  final String label;
  final String value;
  final Widget? trailing;
  final bool emphasise;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 7),
        child: Row(children: [
          Expanded(child: Text(label, style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted))),
          Text(value,
              style: (emphasise ? context.text.titleMedium : context.text.bodyMedium)!
                  .copyWith(fontWeight: FontWeight.w600, fontFeatures: const [FontFeature.tabularFigures()])),
          if (trailing != null) ...[const SizedBox(width: 6), trailing!],
        ]),
      );
}


/// Label for SegmentedButton / chip segments: stays on one line and shrinks to fit narrow phones
/// instead of breaking mid-word.
class SegLabel extends StatelessWidget {
  const SegLabel(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) =>
      FittedBox(fit: BoxFit.scaleDown, child: Text(text, maxLines: 1, softWrap: false));
}
