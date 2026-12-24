import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/format.dart';
import '../core/settings.dart';
import '../core/theme.dart';
import '../features/watchlist/watchlist_controller.dart';
import 'common.dart';

/// Image area for a property. Shows the listing photo when one is licensed, otherwise a branded placeholder.
class PropertyImage extends StatelessWidget {
  const PropertyImage({super.key, this.url, this.height = 160, this.radius = 10});
  final String? url;
  final double height;
  final double radius;

  @override
  Widget build(BuildContext context) {
    final placeholder = Container(
      height: height,
      decoration: BoxDecoration(
        color: AqColors.navy,
        borderRadius: BorderRadius.vertical(top: Radius.circular(radius)),
      ),
      alignment: Alignment.center,
      child: Opacity(opacity: .55, child: LogoMark(size: height * .38)),
    );
    if (url == null || url!.isEmpty) return placeholder;
    return ClipRRect(
      borderRadius: BorderRadius.vertical(top: Radius.circular(radius)),
      child: Image.network(url!, height: height, width: double.infinity, fit: BoxFit.cover,
          errorBuilder: (_, _, _) => placeholder),
    );
  }
}

class SaveButton extends ConsumerWidget {
  const SaveButton({super.key, required this.propertyId, this.onDark = false});
  final String propertyId;
  final bool onDark;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final saved = ref.watch(savedIdsProvider).value?.contains('property:$propertyId') ?? false;
    return IconButton(
      tooltip: saved ? 'Remove from watchlist' : 'Save to watchlist',
      style: onDark ? IconButton.styleFrom(backgroundColor: Colors.black.withValues(alpha: .35)) : null,
      icon: Icon(saved ? Icons.bookmark_rounded : Icons.bookmark_border_rounded,
          color: saved ? context.aq.premium : (onDark ? Colors.white : null)),
      onPressed: () => ref.read(savedIdsProvider.notifier).toggle(context, 'property', propertyId),
    );
  }
}

class CompareToggle extends ConsumerWidget {
  const CompareToggle({super.key, required this.property});
  final Map<String, dynamic> property;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final selected = ref.watch(compareProvider).any((p) => p['id'] == property['id']);
    return IconButton(
      tooltip: selected ? 'Remove from comparison' : 'Add to comparison',
      icon: Icon(selected ? Icons.compare_arrows_rounded : Icons.add_chart_outlined,
          color: selected ? context.aq.accent : null),
      onPressed: () {
        final ok = ref.read(compareProvider.notifier).toggle(property);
        if (!ok) {
          showMessage(context, 'You can compare up to ${CompareSelection.max} properties.', error: true);
        } else {
          final n = ref.read(compareProvider).length;
          showMessage(context, selected ? 'Removed from comparison' : 'Added to comparison ($n/${CompareSelection.max})');
        }
      },
    );
  }
}

class PropertyCard extends StatelessWidget {
  const PropertyCard(this.p, {super.key, this.width});
  final Map<String, dynamic> p;
  final double? width;

  @override
  Widget build(BuildContext context) {
    final t = context.aq;
    final rentBasis = p['annual_rent_basis'] as String? ?? 'unavailable';
    return SizedBox(
      width: width,
      child: Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => context.push('/property/${p['id']}'),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
            Stack(children: [
              PropertyImage(url: p['image'] as String?, height: 150),
              Positioned(top: 4, right: 4, child: SaveButton(propertyId: p['id'] as String, onDark: true)),
              Positioned(
                left: Sp.sm,
                bottom: Sp.sm,
                child: Wrap(spacing: 6, children: [
                  if (p['is_demo_data'] == true) const DemoBadge(solid: true),
                  if (p['completion_status'] == 'off_plan') const Pill('Off-plan', color: AqColors.gold, solid: true),
                ]),
              ),
            ]),
            Padding(
              padding: const EdgeInsets.fromLTRB(Sp.md, Sp.md, Sp.md, Sp.sm),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(aed(p['asking_price']), style: context.text.titleLarge),
                const SizedBox(height: 2),
                Text(p['title'] as String, maxLines: 1, overflow: TextOverflow.ellipsis, style: context.text.titleSmall),
                const SizedBox(height: 2),
                Text(
                  [p['area']?['name'], if (p['developer'] != null) p['developer']['name']].join(' · '),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.bodySmall!.copyWith(color: t.textMuted),
                ),
                const SizedBox(height: Sp.sm),
                Wrap(spacing: Sp.md, runSpacing: 4, children: [
                  _Spec(Icons.bed_outlined, beds(p['bedrooms'] as int)),
                  _Spec(Icons.square_foot_rounded, sqft(p['size_sqft'])),
                  _Spec(Icons.apartment_rounded, titleCase(p['property_type'] as String)),
                ]),
                const SizedBox(height: Sp.sm),
                const Divider(),
                const SizedBox(height: Sp.sm),
                Row(children: [
                  Expanded(
                    child: p['gross_yield_pct'] != null
                        ? Text.rich(TextSpan(children: [
                            TextSpan(text: pct(p['gross_yield_pct']), style: TextStyle(color: t.positive, fontWeight: FontWeight.w700)),
                            TextSpan(text: ' est. gross yield'),
                          ]), style: context.text.bodySmall)
                        : Text('Listing rent not provided', style: context.text.bodySmall!.copyWith(color: t.textMuted)),
                  ),
                  if (rentBasis != 'unavailable') BasisLabel(rentBasis),
                  const SizedBox(width: 6),
                  VerificationBadge(p['verification_status'] as String),
                ]),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

class _Spec extends StatelessWidget {
  const _Spec(this.icon, this.label);
  final IconData icon;
  final String label;
  @override
  Widget build(BuildContext context) => Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 15, color: context.aq.textMuted),
        const SizedBox(width: 4),
        Text(label, style: context.text.bodySmall),
      ]);
}

/// Compact horizontal list row used in search results and AI answers.
class PropertyListTile extends StatelessWidget {
  const PropertyListTile(this.p, {super.key, this.trailing});
  final Map<String, dynamic> p;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => context.push('/property/${p['id']}'),
          child: Row(children: [
            SizedBox(
              width: 96,
              height: 96,
              child: Container(
                color: AqColors.navy,
                alignment: Alignment.center,
                child: (p['image'] as String?)?.isNotEmpty == true
                    ? Image.network(p['image'], fit: BoxFit.cover, width: 96, height: 96,
                        errorBuilder: (_, _, _) => const Opacity(opacity: .55, child: LogoMark(size: 34)))
                    : const Opacity(opacity: .55, child: LogoMark(size: 34)),
              ),
            ),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.all(Sp.md),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(aed(p['asking_price']), style: context.text.titleMedium),
                  Text(p['title'], maxLines: 1, overflow: TextOverflow.ellipsis, style: context.text.bodySmall),
                  const SizedBox(height: 4),
                  Text(
                    '${p['area']?['name']} · ${beds(p['bedrooms'])} · ${sqft(p['size_sqft'])}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.bodySmall!.copyWith(color: context.aq.textMuted),
                  ),
                  if (p['gross_yield_pct'] != null)
                    Text('${pct(p['gross_yield_pct'])} est. gross yield',
                        style: context.text.labelSmall!.copyWith(color: context.aq.positive)),
                ]),
              ),
            ),
            ?trailing,
          ]),
        ),
      );
}
