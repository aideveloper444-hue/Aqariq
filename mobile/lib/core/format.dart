import 'package:intl/intl.dart';

final _aed = NumberFormat.decimalPattern('en');

num? toNum(Object? v) {
  if (v == null) return null;
  if (v is num) return v;
  return num.tryParse(v.toString());
}

String aed(Object? v, {bool compact = false}) {
  final n = toNum(v);
  if (n == null) return '—';
  if (compact) {
    if (n.abs() >= 1e6) return 'AED ${(n / 1e6).toStringAsFixed(n.abs() >= 1e7 ? 1 : 2)}M';
    if (n.abs() >= 1e3) return 'AED ${(n / 1e3).toStringAsFixed(0)}K';
  }
  return 'AED ${_aed.format(n.round())}';
}

String pct(Object? v, {bool signed = false}) {
  final n = toNum(v);
  if (n == null) return '—';
  final s = n.toStringAsFixed(2);
  return signed && n > 0 ? '+$s%' : '$s%';
}

String sqft(Object? v) {
  final n = toNum(v);
  return n == null ? '—' : '${_aed.format(n.round())} sq ft';
}

String beds(int b) => b == 0 ? 'Studio' : '$b bed';

String shortDate(Object? v) {
  if (v == null) return '—';
  final d = DateTime.tryParse(v.toString());
  return d == null ? v.toString() : DateFormat('d MMM yyyy').format(d.toLocal());
}

String monthLabel(Object? v) {
  final d = DateTime.tryParse(v.toString());
  return d == null ? '' : DateFormat('MMM yy').format(d);
}

String titleCase(String s) =>
    s.replaceAll('_', ' ').split(' ').map((w) => w.isEmpty ? w : '${w[0].toUpperCase()}${w.substring(1)}').join(' ');
