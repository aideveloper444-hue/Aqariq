import 'package:flutter/material.dart';

import '../core/theme.dart';

/// Area photo with a branded placeholder when no licensed photo exists (or it fails to load).
class AreaPhoto extends StatelessWidget {
  const AreaPhoto({super.key, required this.url, required this.name, this.radius = 14, this.iconSize = 32});

  final String? url;
  final String name;
  final double radius;
  final double iconSize;

  @override
  Widget build(BuildContext context) {
    final placeholder = DecoratedBox(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AqColors.navy, AqColors.royal],
        ),
      ),
      child: Center(child: Icon(Icons.location_city_rounded, color: AqColors.gold, size: iconSize)),
    );
    final u = url;
    return ClipRRect(
      borderRadius: BorderRadius.circular(radius),
      child: u == null || u.isEmpty
          ? placeholder
          : Image.network(
              u,
              fit: BoxFit.cover,
              semanticLabel: name,
              errorBuilder: (_, _, _) => placeholder,
              loadingBuilder: (context, child, progress) =>
                  progress == null ? child : ColoredBox(color: context.aq.line),
            ),
    );
  }
}
