import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';

import '../core/format.dart';
import '../core/theme.dart';

class SeriesData {
  const SeriesData(this.label, this.points, this.color);
  final String label;
  final List<({String period, double value})> points;
  final Color color;

  static List<({String period, double value})> fromApi(List? raw) => [
        for (final p in raw ?? const [])
          if (toNum(p['value']) != null) (period: p['period'].toString(), value: toNum(p['value'])!.toDouble()),
      ];
}

/// Line chart for time series. The y-axis is never truncated to exaggerate movement:
/// it starts at zero unless the data range is narrow relative to its level, in which case
/// the visible range is labelled on the axis.
class TrendChart extends StatelessWidget {
  const TrendChart({super.key, required this.series, this.height = 200, this.format});
  final List<SeriesData> series;
  final double height;
  final String Function(double)? format;

  @override
  Widget build(BuildContext context) {
    final t = context.aq;
    final valid = series.where((s) => s.points.length >= 2).toList();
    if (valid.isEmpty) {
      return SizedBox(
        height: height,
        child: Center(child: Text('Not enough data to chart', style: context.text.bodySmall!.copyWith(color: t.textMuted))),
      );
    }
    final periods = valid.first.points.map((p) => p.period).toList();
    final all = valid.expand((s) => s.points.map((p) => p.value));
    final maxV = all.reduce(math.max), minV = all.reduce(math.min);
    final pad = (maxV - minV) * .15 + maxV * .02;
    final minY = math.max(0.0, minV - pad);
    final fmt = format ?? (v) => v >= 1000 ? '${(v / 1000).toStringAsFixed(1)}k' : v.toStringAsFixed(v < 20 ? 1 : 0);

    return SizedBox(
      height: height,
      child: LineChart(LineChartData(
        minY: minY,
        maxY: maxV + pad,
        gridData: FlGridData(
          drawVerticalLine: false,
          getDrawingHorizontalLine: (_) => FlLine(color: t.line, strokeWidth: 1),
        ),
        borderData: FlBorderData(show: false),
        titlesData: FlTitlesData(
          topTitles: const AxisTitles(),
          rightTitles: const AxisTitles(),
          leftTitles: AxisTitles(
            sideTitles: SideTitles(
              showTitles: true,
              reservedSize: 44,
              getTitlesWidget: (v, meta) => (v == meta.min || v == meta.max)
                  ? const SizedBox.shrink()
                  : Text(fmt(v), style: context.text.labelSmall!.copyWith(color: t.textMuted)),
            ),
          ),
          bottomTitles: AxisTitles(
            sideTitles: SideTitles(
              showTitles: true,
              reservedSize: 24,
              interval: math.max(1, (periods.length / 4).floorToDouble()),
              getTitlesWidget: (v, meta) {
                final i = v.toInt();
                if (i < 0 || i >= periods.length || v != i.toDouble()) return const SizedBox.shrink();
                // fl_chart always labels the last point too; drop it when it is off-interval so labels don't overlap.
                final step = math.max(1, (periods.length / 4).floor());
                if (v == meta.max && i % step != 0) return const SizedBox.shrink();
                return Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(monthLabel(periods[i]), style: context.text.labelSmall!.copyWith(color: t.textMuted)),
                );
              },
            ),
          ),
        ),
        lineTouchData: LineTouchData(
          touchTooltipData: LineTouchTooltipData(
            getTooltipColor: (_) => AqColors.navy,
            getTooltipItems: (spots) => [
              for (final s in spots)
                LineTooltipItem(
                  '${valid[s.barIndex].label}\n${monthLabel(periods[s.x.toInt()])}: ${fmt(s.y)}',
                  const TextStyle(color: Colors.white, fontSize: 12),
                ),
            ],
          ),
        ),
        lineBarsData: [
          for (final s in valid)
            LineChartBarData(
              spots: [for (var i = 0; i < s.points.length; i++) FlSpot(i.toDouble(), s.points[i].value)],
              isCurved: true,
              preventCurveOverShooting: true,
              color: s.color,
              barWidth: 2.2,
              dotData: const FlDotData(show: false),
              belowBarData: valid.length == 1
                  ? BarAreaData(show: true, color: s.color.withValues(alpha: .08))
                  : BarAreaData(show: false),
            ),
        ],
      )),
    );
  }
}

class Legend extends StatelessWidget {
  const Legend(this.items, {super.key});
  final List<(String, Color)> items;
  @override
  Widget build(BuildContext context) => Wrap(spacing: Sp.lg, runSpacing: 4, children: [
        for (final (label, color) in items)
          Row(mainAxisSize: MainAxisSize.min, children: [
            Container(width: 10, height: 10, decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(2))),
            const SizedBox(width: 6),
            Text(label, style: context.text.labelSmall),
          ]),
      ]);
}

/// Grouped bar chart, zero-based, e.g. income vs expenses per year.
class GroupedBars extends StatelessWidget {
  const GroupedBars({super.key, required this.labels, required this.groups, this.height = 200});
  final List<String> labels;
  final List<SeriesBars> groups;
  final double height;

  @override
  Widget build(BuildContext context) {
    final t = context.aq;
    final all = groups.expand((g) => g.values);
    final maxV = all.isEmpty ? 1.0 : all.reduce(math.max);
    final minV = all.isEmpty ? 0.0 : math.min(0.0, all.reduce(math.min));
    return SizedBox(
      height: height,
      child: BarChart(BarChartData(
        maxY: maxV * 1.15,
        minY: minV * 1.15,
        gridData: FlGridData(drawVerticalLine: false, getDrawingHorizontalLine: (_) => FlLine(color: t.line, strokeWidth: 1)),
        borderData: FlBorderData(show: false),
        titlesData: FlTitlesData(
          topTitles: const AxisTitles(),
          rightTitles: const AxisTitles(),
          leftTitles: AxisTitles(
            sideTitles: SideTitles(
              showTitles: true,
              reservedSize: 44,
              getTitlesWidget: (v, meta) => (v == meta.max)
                  ? const SizedBox.shrink()
                  : Text(_k(v), style: context.text.labelSmall!.copyWith(color: t.textMuted)),
            ),
          ),
          bottomTitles: AxisTitles(
            sideTitles: SideTitles(
              showTitles: true,
              getTitlesWidget: (v, meta) => Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(labels[v.toInt()], style: context.text.labelSmall!.copyWith(color: t.textMuted)),
              ),
            ),
          ),
        ),
        barTouchData: BarTouchData(
          touchTooltipData: BarTouchTooltipData(
            getTooltipColor: (_) => AqColors.navy,
            getTooltipItem: (g, gi, rod, ri) =>
                BarTooltipItem('${groups[ri].label}: ${aed(rod.toY)}', const TextStyle(color: Colors.white, fontSize: 12)),
          ),
        ),
        barGroups: [
          for (var i = 0; i < labels.length; i++)
            BarChartGroupData(x: i, barsSpace: 3, barRods: [
              for (final g in groups)
                BarChartRodData(
                  toY: g.values[i],
                  color: g.color,
                  width: math.max(4, 40 / (labels.length * groups.length)),
                  borderRadius: BorderRadius.circular(2),
                ),
            ]),
        ],
      )),
    );
  }

  static String _k(double v) => v.abs() >= 1e6
      ? '${(v / 1e6).toStringAsFixed(1)}M'
      : v.abs() >= 1000
          ? '${(v / 1000).toStringAsFixed(0)}k'
          : v.toStringAsFixed(0);
}

class SeriesBars {
  const SeriesBars(this.label, this.values, this.color);
  final String label;
  final List<double> values;
  final Color color;
}
