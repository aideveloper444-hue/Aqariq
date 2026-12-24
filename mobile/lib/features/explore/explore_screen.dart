import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';

import '../../core/api.dart';
import '../../core/config.dart';
import '../../core/format.dart';
import '../../core/theme.dart';
import '../../core/responsive.dart';
import '../../widgets/common.dart';
import '../../widgets/property_card.dart';
import '../onboarding/onboarding_screens.dart' show locations;

class Filters {
  String q = '';
  double? minPrice, maxPrice, minSize, maxSize;
  Set<String> areas = {}, types = {}, developers = {};
  Set<int> bedrooms = {};
  int? minBathrooms;
  String? completion; // ready | off_plan
  bool? furnished;
  bool verifiedOnly = false;
  String? completionBefore;
  String sort = 'relevance';
  String? bbox;

  int get activeCount => [
        minPrice != null || maxPrice != null,
        areas.isNotEmpty,
        types.isNotEmpty,
        bedrooms.isNotEmpty,
        minBathrooms != null,
        minSize != null || maxSize != null,
        completion != null,
        developers.isNotEmpty,
        furnished != null,
        verifiedOnly,
        completionBefore != null,
        bbox != null,
      ].where((x) => x).length;

  Map<String, dynamic> toQuery() => {
        if (q.isNotEmpty) 'q': q,
        if (minPrice != null) 'min_price': minPrice!.round(),
        if (maxPrice != null) 'max_price': maxPrice!.round(),
        if (minSize != null) 'min_size': minSize!.round(),
        if (maxSize != null) 'max_size': maxSize!.round(),
        if (areas.isNotEmpty) 'area': areas.toList(),
        if (types.isNotEmpty) 'type': types.toList(),
        if (bedrooms.isNotEmpty) 'bedrooms': bedrooms.toList(),
        if (developers.isNotEmpty) 'developer': developers.toList(),
        if (minBathrooms != null) 'min_bathrooms': minBathrooms,
        if (completion != null) 'completion': completion,
        if (furnished != null) 'furnished': furnished,
        if (verifiedOnly) 'verified_only': true,
        if (completionBefore != null) 'completion_before': completionBefore,
        if (bbox != null) 'bbox': bbox,
        'sort': sort,
      };

  Filters copy() => Filters()
    ..q = q
    ..minPrice = minPrice
    ..maxPrice = maxPrice
    ..minSize = minSize
    ..maxSize = maxSize
    ..areas = {...areas}
    ..types = {...types}
    ..developers = {...developers}
    ..bedrooms = {...bedrooms}
    ..minBathrooms = minBathrooms
    ..completion = completion
    ..furnished = furnished
    ..verifiedOnly = verifiedOnly
    ..completionBefore = completionBefore
    ..sort = sort
    ..bbox = bbox;
}

const _sorts = {
  'relevance': 'Most relevant',
  'price_asc': 'Price: Low to High',
  'price_desc': 'Price: High to Low',
  'newest': 'Newest',
  'yield_desc': 'Highest estimated gross yield',
};

class ExploreScreen extends ConsumerStatefulWidget {
  const ExploreScreen({super.key, this.initialQuery = const {}});
  final Map<String, String> initialQuery;
  @override
  ConsumerState<ExploreScreen> createState() => _ExploreScreenState();
}

class _ExploreScreenState extends ConsumerState<ExploreScreen> {
  final _filters = Filters();
  final _search = TextEditingController();
  final _scroll = ScrollController();
  final List<Map<String, dynamic>> _items = [];
  int _page = 1, _total = 0;
  bool _loading = false, _mapView = false;
  Object? _error;
  Timer? _debounce;
  int _requestId = 0;

  @override
  void initState() {
    super.initState();
    final area = widget.initialQuery['area'];
    if (area != null) _filters.areas.add(area);
    _scroll.addListener(() {
      if (_scroll.position.pixels > _scroll.position.maxScrollExtent - 400) _load();
    });
    _reload();
  }

  @override
  void didUpdateWidget(covariant ExploreScreen old) {
    super.didUpdateWidget(old);
    final area = widget.initialQuery['area'];
    if (area != null && !_filters.areas.contains(area)) {
      _filters.areas = {area};
      _reload();
    }
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _reload() {
    _items.clear();
    _page = 1;
    _total = 0;
    _error = null;
    _loading = false;
    _requestId++;
    _load();
  }

  Future<void> _load() async {
    if (_loading || (_items.isNotEmpty && _items.length >= _total)) return;
    final id = _requestId;
    setState(() => _loading = true);
    try {
      final r = await ref.read(apiProvider).get<Map<String, dynamic>>('/properties',
          query: {..._filters.toQuery(), 'page': _page, 'page_size': 20});
      if (id != _requestId || !mounted) return;
      setState(() {
        _items.addAll((r['items'] as List).cast<Map<String, dynamic>>());
        _total = r['total'] as int;
        _page++;
      });
    } on ApiException catch (e) {
      if (id == _requestId && mounted) setState(() => _error = e);
    } finally {
      if (id == _requestId && mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openFilters() async {
    final result = await showModalBottomSheet<Filters>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => FilterSheet(initial: _filters.copy()),
    );
    if (result != null) {
      setState(() {
        _filters
          ..minPrice = result.minPrice
          ..maxPrice = result.maxPrice
          ..minSize = result.minSize
          ..maxSize = result.maxSize
          ..areas = result.areas
          ..types = result.types
          ..developers = result.developers
          ..bedrooms = result.bedrooms
          ..minBathrooms = result.minBathrooms
          ..completion = result.completion
          ..furnished = result.furnished
          ..verifiedOnly = result.verifiedOnly
          ..completionBefore = result.completionBefore;
      });
      _reload();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Explore'),
        actions: [
          IconButton(
            tooltip: _mapView ? 'List view' : 'Map view',
            icon: Icon(_mapView ? Icons.view_list_rounded : Icons.map_outlined),
            onPressed: () => setState(() => _mapView = !_mapView),
          ),
        ],
      ),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.sm),
          child: Row(children: [
            Expanded(
              child: TextField(
                controller: _search,
                textInputAction: TextInputAction.search,
                decoration: InputDecoration(
                  prefixIcon: const Icon(Icons.search_rounded),
                  hintText: 'Search properties, projects or locations...',
                  suffixIcon: _search.text.isEmpty
                      ? null
                      : IconButton(
                          icon: const Icon(Icons.close_rounded),
                          onPressed: () {
                            _search.clear();
                            _filters.q = '';
                            _reload();
                          }),
                ),
                onChanged: (v) {
                  _debounce?.cancel();
                  _debounce = Timer(const Duration(milliseconds: 400), () {
                    _filters.q = v.trim();
                    _reload();
                  });
                },
              ),
            ),
            const SizedBox(width: Sp.sm),
            Badge(
              isLabelVisible: _filters.activeCount > 0,
              label: Text('${_filters.activeCount}'),
              child: IconButton.outlined(
                tooltip: 'Filters',
                style: IconButton.styleFrom(minimumSize: const Size(48, 48), side: BorderSide(color: context.aq.line)),
                icon: const Icon(Icons.tune_rounded),
                onPressed: _openFilters,
              ),
            ),
          ]),
        ),
        _QuickFilters(filters: _filters, onChanged: () => setState(_reload)),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          child: Row(children: [
            Text(_loading && _items.isEmpty ? 'Searching…' : '$_total properties',
                style: context.text.labelMedium!.copyWith(color: context.aq.textMuted)),
            if (_filters.bbox != null) ...[
              const SizedBox(width: Sp.sm),
              InputChip(
                label: const Text('Map area'),
                onDeleted: () {
                  _filters.bbox = null;
                  _reload();
                },
              ),
            ],
            const Spacer(),
            PopupMenuButton<String>(
              initialValue: _filters.sort,
              onSelected: (s) {
                _filters.sort = s;
                _reload();
              },
              itemBuilder: (_) => [for (final e in _sorts.entries) PopupMenuItem(value: e.key, child: Text(e.value))],
              child: Row(children: [
                const Icon(Icons.sort_rounded, size: 18),
                const SizedBox(width: 4),
                Text(_sorts[_filters.sort]!, style: context.text.labelMedium),
              ]),
            ),
          ]),
        ),
        const SizedBox(height: Sp.sm),
        Expanded(
          child: _mapView
              ? ExploreMap(
                  filters: _filters,
                  onSearchArea: (bbox) {
                    _filters.bbox = bbox;
                    _reload();
                  },
                )
              : _list(),
        ),
      ]),
    );
  }

  Widget _list() {
    if (_error != null && _items.isEmpty) return ErrorState(_error!, onRetry: _reload);
    if (_loading && _items.isEmpty) return const LoadingList(height: 300, count: 2);
    if (_items.isEmpty) {
      return const EmptyState(icon: Icons.search_off_rounded, title: 'No properties match',
          message: 'Try widening your price range or removing filters.');
    }
    Widget card(Map<String, dynamic> p) => Stack(children: [
          PropertyCard(p),
          Positioned(right: 4, top: 156, child: CompareToggle(property: p)),
        ]);
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: LayoutBuilder(builder: (context, c) {
        // One card per row on phones; a grid of cards (rows of [cols]) on wider screens.
        final cols = columnsFor(c.maxWidth - Sp.lg * 2, 340, spacing: Sp.md);
        final rows = (_items.length / cols).ceil();
        return ListView.separated(
          controller: _scroll,
          padding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.xxl),
          itemCount: rows + (_items.length < _total ? 1 : 0),
          separatorBuilder: (_, _) => const SizedBox(height: Sp.md),
          itemBuilder: (_, r) {
            if (r >= rows) {
              return const Padding(padding: EdgeInsets.all(Sp.lg), child: Center(child: CircularProgressIndicator()));
            }
            if (cols == 1) return card(_items[r]);
            return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              for (var k = 0; k < cols; k++) ...[
                if (k > 0) const SizedBox(width: Sp.md),
                Expanded(child: r * cols + k < _items.length ? card(_items[r * cols + k]) : const SizedBox.shrink()),
              ],
            ]);
          },
        );
      }),
    );
  }
}

class _QuickFilters extends StatelessWidget {
  const _QuickFilters({required this.filters, required this.onChanged});
  final Filters filters;
  final VoidCallback onChanged;
  @override
  Widget build(BuildContext context) => SizedBox(
        height: 44,
        child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: Sp.lg), children: [
          FilterChip(
            label: const Text('Ready'),
            selected: filters.completion == 'ready',
            onSelected: (s) {
              filters.completion = s ? 'ready' : null;
              onChanged();
            },
          ),
          const SizedBox(width: Sp.sm),
          FilterChip(
            label: const Text('Off-plan'),
            selected: filters.completion == 'off_plan',
            onSelected: (s) {
              filters.completion = s ? 'off_plan' : null;
              onChanged();
            },
          ),
          const SizedBox(width: Sp.sm),
          FilterChip(
            label: const Text('Under AED 1M'),
            selected: filters.maxPrice == 1000000 && filters.minPrice == null,
            onSelected: (s) {
              filters.maxPrice = s ? 1000000 : null;
              filters.minPrice = null;
              onChanged();
            },
          ),
          const SizedBox(width: Sp.sm),
          FilterChip(
            label: const Text('Verified only'),
            selected: filters.verifiedOnly,
            onSelected: (s) {
              filters.verifiedOnly = s;
              onChanged();
            },
          ),
          for (final b in [1, 2, 3]) ...[
            const SizedBox(width: Sp.sm),
            FilterChip(
              label: Text('$b bed'),
              selected: filters.bedrooms.contains(b),
              onSelected: (s) {
                s ? filters.bedrooms.add(b) : filters.bedrooms.remove(b);
                onChanged();
              },
            ),
          ],
        ]),
      );
}

class FilterSheet extends ConsumerStatefulWidget {
  const FilterSheet({super.key, required this.initial});
  final Filters initial;
  @override
  ConsumerState<FilterSheet> createState() => _FilterSheetState();
}

class _FilterSheetState extends ConsumerState<FilterSheet> {
  late final f = widget.initial;
  late final _minP = TextEditingController(text: f.minPrice?.round().toString() ?? '');
  late final _maxP = TextEditingController(text: f.maxPrice?.round().toString() ?? '');
  late final _minS = TextEditingController(text: f.minSize?.round().toString() ?? '');
  late final _maxS = TextEditingController(text: f.maxSize?.round().toString() ?? '');
  List _developers = [];

  @override
  void initState() {
    super.initState();
    ref.read(apiProvider).get<List>('/developers').then((d) {
      if (mounted) setState(() => _developers = d);
    }).catchError((_) {});
  }

  @override
  void dispose() {
    for (final c in [_minP, _maxP, _minS, _maxS]) {
      c.dispose();
    }
    super.dispose();
  }

  Widget _label(String s) => Padding(
        padding: const EdgeInsets.only(top: Sp.lg, bottom: Sp.sm),
        child: Text(s, style: context.text.titleSmall),
      );

  Widget _range(TextEditingController a, TextEditingController b, String hintA, String hintB) => Row(children: [
        Expanded(child: TextField(controller: a, keyboardType: TextInputType.number, decoration: InputDecoration(hintText: hintA))),
        const SizedBox(width: Sp.sm),
        Expanded(child: TextField(controller: b, keyboardType: TextInputType.number, decoration: InputDecoration(hintText: hintB))),
      ]);

  @override
  Widget build(BuildContext context) {
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: .9,
      maxChildSize: .95,
      builder: (_, scroll) => Column(children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          child: Row(children: [
            Text('Filters', style: context.text.titleLarge),
            const Spacer(),
            TextButton(
              onPressed: () => Navigator.pop(context, Filters()..sort = f.sort..q = f.q),
              child: const Text('Reset'),
            ),
          ]),
        ),
        Expanded(
          child: ListView(controller: scroll, padding: const EdgeInsets.symmetric(horizontal: Sp.lg), children: [
            _label('Price (AED)'),
            _range(_minP, _maxP, 'Minimum price', 'Maximum price'),
            _label('Location'),
            Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
              for (final (slug, name) in locations)
                FilterChip(label: Text(name), selected: f.areas.contains(slug),
                    onSelected: (s) => setState(() => s ? f.areas.add(slug) : f.areas.remove(slug))),
            ]),
            _label('Property type'),
            Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
              for (final t in ['apartment', 'villa', 'townhouse', 'penthouse', 'office', 'retail'])
                FilterChip(label: Text(titleCase(t)), selected: f.types.contains(t),
                    onSelected: (s) => setState(() => s ? f.types.add(t) : f.types.remove(t))),
            ]),
            _label('Bedrooms'),
            Wrap(spacing: Sp.sm, children: [
              for (final b in [0, 1, 2, 3, 4, 5])
                FilterChip(label: Text(b == 0 ? 'Studio' : (b == 5 ? '5' : '$b')), selected: f.bedrooms.contains(b),
                    onSelected: (s) => setState(() => s ? f.bedrooms.add(b) : f.bedrooms.remove(b))),
            ]),
            _label('Bathrooms (minimum)'),
            Wrap(spacing: Sp.sm, children: [
              for (final b in [1, 2, 3, 4])
                ChoiceChip(label: Text('$b+'), selected: f.minBathrooms == b,
                    onSelected: (s) => setState(() => f.minBathrooms = s ? b : null)),
            ]),
            _label('Area (sq ft)'),
            _range(_minS, _maxS, 'Min size', 'Max size'),
            _label('Completion'),
            Wrap(spacing: Sp.sm, children: [
              ChoiceChip(label: const Text('Ready property'), selected: f.completion == 'ready',
                  onSelected: (s) => setState(() => f.completion = s ? 'ready' : null)),
              ChoiceChip(label: const Text('Off-plan property'), selected: f.completion == 'off_plan',
                  onSelected: (s) => setState(() => f.completion = s ? 'off_plan' : null)),
            ]),
            if (f.completion == 'off_plan') ...[
              _label('Completion by'),
              Wrap(spacing: Sp.sm, children: [
                for (final y in [DateTime.now().year + 1, DateTime.now().year + 2, DateTime.now().year + 3])
                  ChoiceChip(label: Text('End of $y'), selected: f.completionBefore == '$y-12-31',
                      onSelected: (s) => setState(() => f.completionBefore = s ? '$y-12-31' : null)),
              ]),
            ],
            _label('Furnishing'),
            Wrap(spacing: Sp.sm, children: [
              ChoiceChip(label: const Text('Furnished'), selected: f.furnished == true,
                  onSelected: (s) => setState(() => f.furnished = s ? true : null)),
              ChoiceChip(label: const Text('Unfurnished'), selected: f.furnished == false,
                  onSelected: (s) => setState(() => f.furnished = s ? false : null)),
            ]),
            if (_developers.isNotEmpty) ...[
              _label('Developer'),
              Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
                for (final d in _developers)
                  FilterChip(label: Text(d['name']), selected: f.developers.contains(d['slug']),
                      onSelected: (s) => setState(() => s ? f.developers.add(d['slug']) : f.developers.remove(d['slug']))),
              ]),
            ],
            const SizedBox(height: Sp.md),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Verified listings only'),
              value: f.verifiedOnly,
              onChanged: (v) => setState(() => f.verifiedOnly = v),
            ),
            const SizedBox(height: Sp.xl),
          ]),
        ),
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: () {
                  double? n(TextEditingController c) => double.tryParse(c.text.replaceAll(',', ''));
                  f
                    ..minPrice = n(_minP)
                    ..maxPrice = n(_maxP)
                    ..minSize = n(_minS)
                    ..maxSize = n(_maxS);
                  if (f.minPrice != null && f.maxPrice != null && f.minPrice! > f.maxPrice!) {
                    showMessage(context, 'Minimum price is above maximum price', error: true);
                    return;
                  }
                  Navigator.pop(context, f);
                },
                child: const Text('Show results'),
              ),
            ),
          ),
        ),
      ]),
    );
  }
}

/// Screen 11 – Map discovery, sharing the same filters as the list.
class ExploreMap extends ConsumerStatefulWidget {
  const ExploreMap({super.key, required this.filters, required this.onSearchArea});
  final Filters filters;
  final void Function(String bbox) onSearchArea;
  @override
  ConsumerState<ExploreMap> createState() => _ExploreMapState();
}

class _ExploreMapState extends ConsumerState<ExploreMap> {
  final _map = MapController();
  List _pins = [];
  Map<String, dynamic>? _selected;
  bool _moved = false;

  String _bbox() {
    final b = _map.camera.visibleBounds;
    return '${b.south.toStringAsFixed(5)},${b.west.toStringAsFixed(5)},${b.north.toStringAsFixed(5)},${b.east.toStringAsFixed(5)}';
  }

  Future<void> _loadPins() async {
    final q = widget.filters.toQuery()..remove('sort');
    q['bbox'] = widget.filters.bbox ?? _bbox();
    q['page_size'] = 100;
    try {
      final r = await ref.read(apiProvider).get<Map<String, dynamic>>('/properties', query: q);
      if (mounted) setState(() => _pins = r['items'] as List);
    } on ApiException catch (e) {
      if (mounted) showMessage(context, e.message, error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Stack(children: [
      FlutterMap(
        mapController: _map,
        options: MapOptions(
          initialCenter: const LatLng(25.135, 55.22),
          initialZoom: 11,
          minZoom: 9,
          maxZoom: 18,
          onMapReady: _loadPins,
          onTap: (_, _) => setState(() => _selected = null),
          onPositionChanged: (_, hasGesture) {
            if (hasGesture && !_moved) setState(() => _moved = true);
          },
        ),
        children: [
          TileLayer(urlTemplate: AppConfig.mapTileUrl, userAgentPackageName: 'ai.aqariq.app'),
          MarkerLayer(markers: [
            for (final p in _pins)
              if (p['latitude'] != null)
                Marker(
                  point: LatLng((p['latitude'] as num).toDouble(), (p['longitude'] as num).toDouble()),
                  width: 86,
                  height: 30,
                  child: GestureDetector(
                    onTap: () => setState(() => _selected = p as Map<String, dynamic>),
                    child: Container(
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: _selected?['id'] == p['id'] ? AqColors.gold : AqColors.navy,
                        borderRadius: BorderRadius.circular(15),
                        boxShadow: const [BoxShadow(color: Colors.black26, blurRadius: 4)],
                      ),
                      child: Text(aed(p['asking_price'], compact: true).replaceFirst('AED ', ''),
                          style: TextStyle(
                              color: _selected?['id'] == p['id'] ? AqColors.navy : Colors.white,
                              fontSize: 12,
                              fontWeight: FontWeight.w700)),
                    ),
                  ),
                ),
          ]),
          const SimpleAttributionWidget(source: Text(AppConfig.mapAttribution)),
        ],
      ),
      if (_moved)
        Positioned(
          top: Sp.md,
          left: 0,
          right: 0,
          child: Center(
            child: FilledButton.icon(
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Search this area'),
              onPressed: () {
                final b = _bbox();
                setState(() => _moved = false);
                widget.onSearchArea(b);
                _loadPins();
              },
            ),
          ),
        ),
      if (_selected != null)
        Positioned(left: Sp.lg, right: Sp.lg, bottom: Sp.lg, child: PropertyListTile(_selected!)),
    ]);
  }
}

void goToExplore(BuildContext context, {String? area}) => context.go(area == null ? '/explore' : '/explore?area=$area');
