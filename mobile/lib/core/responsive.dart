import 'package:flutter/material.dart';

/// Layout breakpoints (Material 3 window size classes).
abstract final class Bp {
  static const double medium = 600; // tablets
  static const double expanded = 840; // side navigation from here
  static const double large = 1200; // extended navigation with labels
  static const double maxApp = 1440; // whole app is centred beyond this width
}

extension ResponsiveContext on BuildContext {
  double get screenWidth => MediaQuery.sizeOf(this).width;
  bool get isExpanded => screenWidth >= Bp.expanded;
}

/// Present above shell screens while the side navigation (with the logo) is visible.
class RailScope extends InheritedWidget {
  const RailScope({super.key, required super.child});
  static bool visible(BuildContext context) => context.dependOnInheritedWidgetOfExactType<RailScope>() != null;
  @override
  bool updateShouldNotify(RailScope oldWidget) => false;
}

/// Number of columns that fit [width] when each column is at least [minTileWidth] wide.
int columnsFor(double width, double minTileWidth, {double spacing = 12, int max = 4}) =>
    ((width + spacing) / (minTileWidth + spacing)).floor().clamp(1, max);

/// Centres the whole app on very wide screens and reports the reduced width through [MediaQuery],
/// so every screen lays out for the space it actually has.
class ContainedApp extends StatelessWidget {
  const ContainedApp({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final mq = MediaQuery.of(context);
    if (mq.size.width <= Bp.maxApp) return child;
    return ColoredBox(
      color: Theme.of(context).colorScheme.surfaceContainerHigh,
      child: Center(
        child: SizedBox(
          width: Bp.maxApp,
          child: MediaQuery(data: mq.copyWith(size: Size(Bp.maxApp, mq.size.height)), child: child),
        ),
      ),
    );
  }
}

/// Limits a page (forms, settings, sign-in) to a readable width on large screens.
class NarrowPage extends StatelessWidget {
  const NarrowPage({super.key, required this.child, this.maxWidth = 560});
  final Widget child;
  final double maxWidth;

  @override
  Widget build(BuildContext context) {
    final mq = MediaQuery.of(context);
    if (mq.size.width <= maxWidth + 48) return child;
    return ColoredBox(
      color: Theme.of(context).colorScheme.surfaceContainerHigh,
      child: Center(
        child: SizedBox(
          width: maxWidth,
          child: Material(
            elevation: 1,
            child: MediaQuery(data: mq.copyWith(size: Size(maxWidth, mq.size.height)), child: child),
          ),
        ),
      ),
    );
  }
}

/// Lays children out in as many equal columns as fit (each at least [minTileWidth]); one column on phones.
/// Non-scrolling, so it can sit inside a ListView.
class ResponsiveGrid extends StatelessWidget {
  const ResponsiveGrid({
    super.key,
    required this.children,
    this.minTileWidth = 360,
    this.spacing = 12,
    this.runSpacing = 12,
    this.maxColumns = 4,
  });

  final List<Widget> children;
  final double minTileWidth;
  final double spacing;
  final double runSpacing;
  final int maxColumns;

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, c) {
        final cols = columnsFor(c.maxWidth, minTileWidth, spacing: spacing, max: maxColumns);
        if (cols == 1) {
          return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            for (var i = 0; i < children.length; i++) ...[
              if (i > 0) SizedBox(height: runSpacing),
              children[i],
            ],
          ]);
        }
        final w = (c.maxWidth - spacing * (cols - 1)) / cols;
        return Wrap(
          spacing: spacing,
          runSpacing: runSpacing,
          children: [for (final ch in children) SizedBox(width: w, child: ch)],
        );
      });
}

/// Rows of equal-height tiles that grow to fit their content (unlike a fixed aspect-ratio grid, text never
/// overflows on narrow phones or with large system font sizes). [columns] tiles per row.
class TileGrid extends StatelessWidget {
  const TileGrid({super.key, required this.children, this.columns = 2, this.spacing = 8});
  final List<Widget> children;
  final int columns;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    final rows = <Widget>[];
    for (var i = 0; i < children.length; i += columns) {
      if (i > 0) rows.add(SizedBox(height: spacing));
      rows.add(IntrinsicHeight(
        child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (var k = 0; k < columns; k++) ...[
            if (k > 0) SizedBox(width: spacing),
            Expanded(child: i + k < children.length ? children[i + k] : const SizedBox.shrink()),
          ],
        ]),
      ));
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: rows);
  }
}
