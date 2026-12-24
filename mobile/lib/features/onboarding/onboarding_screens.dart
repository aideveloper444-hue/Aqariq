import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/auth.dart';
import '../../core/format.dart';
import '../../core/settings.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';

/// Screen 1 – Splash with animated logo reveal.
class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});
  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen> with SingleTickerProviderStateMixin {
  late final _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 1100))..forward();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final fade = CurvedAnimation(parent: _c, curve: Curves.easeOut);
    return Scaffold(
      backgroundColor: AqColors.navy,
      body: Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ScaleTransition(
            scale: Tween(begin: .85, end: 1.0).animate(fade),
            child: FadeTransition(opacity: fade, child: const LogoMark(size: 112)),
          ),
          const SizedBox(height: Sp.xl),
          FadeTransition(
            opacity: CurvedAnimation(parent: _c, curve: const Interval(.4, 1)),
            child: Theme(data: buildTheme(Brightness.dark), child: const Wordmark(size: 22)),
          ),
          const SizedBox(height: Sp.xxl),
          const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2, color: AqColors.gold)),
        ]),
      ),
    );
  }
}

/// Screen 2 – Welcome.
class WelcomeScreen extends ConsumerWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dark = buildTheme(Brightness.dark);
    return Theme(
      data: dark,
      child: Builder(builder: (context) {
        return Scaffold(
          backgroundColor: AqColors.navy,
          body: SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(Sp.xl, Sp.xl, Sp.xl, Sp.lg),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Wordmark(size: 16),
                const Spacer(),
                const Center(child: LogoMark(size: 150)),
                const Spacer(),
                Text('Discover Smarter Real Estate Investments.', style: context.text.headlineMedium!.copyWith(fontSize: 30)),
                const SizedBox(height: Sp.md),
                Text(
                  'Explore Dubai properties, analyse investment opportunities and make informed decisions with AI.',
                  style: context.text.bodyLarge!.copyWith(color: context.aq.textMuted),
                ),
                const SizedBox(height: Sp.xl),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    style: FilledButton.styleFrom(backgroundColor: AqColors.gold, foregroundColor: AqColors.navy),
                    onPressed: () => context.push('/onboarding'),
                    child: const Text('Get Started'),
                  ),
                ),
                const SizedBox(height: Sp.md),
                SizedBox(
                  width: double.infinity,
                  child: OutlinedButton(onPressed: () => context.push('/signin'), child: const Text('Sign In')),
                ),
                const SizedBox(height: Sp.md),
                Center(
                  child: Text('Invest Smarter. Grow Wealthier.',
                      style: context.text.labelMedium!.copyWith(color: context.aq.premium, letterSpacing: .5)),
                ),
              ]),
            ),
          ),
        );
      }),
    );
  }
}

const countries = <(String, String)>[
  ('AE', 'United Arab Emirates'), ('SA', 'Saudi Arabia'), ('GB', 'United Kingdom'), ('IN', 'India'),
  ('US', 'United States'), ('DE', 'Germany'), ('FR', 'France'), ('RU', 'Russia'), ('CN', 'China'),
  ('PK', 'Pakistan'), ('EG', 'Egypt'), ('KW', 'Kuwait'), ('QA', 'Qatar'), ('BH', 'Bahrain'), ('OM', 'Oman'),
  ('CA', 'Canada'), ('AU', 'Australia'), ('IT', 'Italy'), ('NL', 'Netherlands'), ('LB', 'Lebanon'),
  ('JO', 'Jordan'), ('NG', 'Nigeria'), ('ZA', 'South Africa'), ('SG', 'Singapore'), ('TR', 'Türkiye'),
];

const objectives = <(String, String, IconData)>[
  ('rental_income', 'Rental Income', Icons.payments_outlined),
  ('capital_appreciation', 'Capital Appreciation', Icons.trending_up_rounded),
  ('personal_residence', 'Personal Residence', Icons.home_outlined),
  ('off_plan', 'Off-plan Investment', Icons.construction_rounded),
  ('commercial', 'Commercial Property', Icons.storefront_outlined),
  ('long_term', 'Long-term Investment', Icons.hourglass_bottom_rounded),
];

const budgets = <(String, double?, double?)>[
  ('Under AED 750K', null, 750000),
  ('AED 750K – 1.5M', 750000, 1500000),
  ('AED 1.5M – 3M', 1500000, 3000000),
  ('AED 3M – 6M', 3000000, 6000000),
  ('AED 6M – 15M', 6000000, 15000000),
  ('Above AED 15M', 15000000, null),
];

const locations = <(String, String)>[
  ('downtown-dubai', 'Downtown Dubai'), ('dubai-marina', 'Dubai Marina'), ('business-bay', 'Business Bay'),
  ('palm-jumeirah', 'Palm Jumeirah'), ('dubai-hills-estate', 'Dubai Hills Estate'),
  ('jumeirah-village-circle', 'Jumeirah Village Circle'), ('dubai-creek-harbour', 'Dubai Creek Harbour'),
  ('jumeirah-lake-towers', 'Jumeirah Lake Towers'),
];

/// Screens 3–6 – country, objective, budget, preferred locations.
class OnboardingFlow extends ConsumerStatefulWidget {
  const OnboardingFlow({super.key});
  @override
  ConsumerState<OnboardingFlow> createState() => _OnboardingFlowState();
}

class _OnboardingFlowState extends ConsumerState<OnboardingFlow> {
  final _page = PageController();
  int _step = 0;
  String _countryFilter = '';
  int? _budgetIndex;

  OnboardingDraft get d => ref.read(onboardingDraftProvider);

  bool get _canContinue => switch (_step) {
        0 => d.country != null,
        1 => d.objectives.isNotEmpty,
        2 => _budgetIndex != null,
        _ => d.locations.isNotEmpty,
      };

  void _next() {
    if (_step == 3) {
      ref.read(onboardingSeenProvider.notifier).markSeen();
      context.push('/signup');
      return;
    }
    setState(() => _step++);
    _page.nextPage(duration: const Duration(milliseconds: 260), curve: Curves.easeOut);
  }

  void _back() {
    if (_step == 0) {
      context.pop();
      return;
    }
    setState(() => _step--);
    _page.previousPage(duration: const Duration(milliseconds: 260), curve: Curves.easeOut);
  }

  @override
  Widget build(BuildContext context) {
    const titles = ['Where do you live?', 'What is your investment objective?', 'What is your budget?', 'Which areas interest you?'];
    const subtitles = [
      'We use this to tailor currency and content. You can change it later.',
      'Select all that apply.',
      'Approximate purchase budget in AED.',
      'Choose one or more Dubai communities.',
    ];
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(icon: const Icon(Icons.arrow_back_rounded), onPressed: _back),
        title: Text('Step ${_step + 1} of 4', style: context.text.labelLarge),
      ),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(value: (_step + 1) / 4, minHeight: 4, backgroundColor: context.aq.line),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.xl, Sp.lg, Sp.lg),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(titles[_step], style: context.text.headlineSmall),
            const SizedBox(height: Sp.xs),
            Text(subtitles[_step], style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
          ]),
        ),
        Expanded(
          child: PageView(
            controller: _page,
            physics: const NeverScrollableScrollPhysics(),
            children: [_countryStep(), _objectiveStep(), _budgetStep(), _locationStep()],
          ),
        ),
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: SizedBox(
              width: double.infinity,
              child: FilledButton(onPressed: _canContinue ? _next : null, child: Text(_step == 3 ? 'Create account' : 'Continue')),
            ),
          ),
        ),
      ]),
    );
  }

  Widget _countryStep() {
    final list = countries.where((c) => c.$2.toLowerCase().contains(_countryFilter.toLowerCase())).toList();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        child: TextField(
          decoration: const InputDecoration(prefixIcon: Icon(Icons.search_rounded), hintText: 'Search country'),
          onChanged: (v) => setState(() => _countryFilter = v),
        ),
      ),
      Expanded(
        child: ListView.builder(
          padding: const EdgeInsets.symmetric(vertical: Sp.sm),
          itemCount: list.length,
          itemBuilder: (_, i) {
            final (code, name) = list[i];
            return RadioListTile<String>.adaptive(
              value: code,
              // ignore: deprecated_member_use
              groupValue: d.country,
              // ignore: deprecated_member_use
              onChanged: (v) => setState(() => d.country = v),
              title: Text(name),
            );
          },
        ),
      ),
    ]);
  }

  Widget _objectiveStep() => ListView(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        children: [
          for (final (key, label, icon) in objectives)
            Padding(
              padding: const EdgeInsets.only(bottom: Sp.sm),
              child: _SelectTile(
                icon: icon,
                label: label,
                selected: d.objectives.contains(key),
                onTap: () => setState(() => d.objectives.contains(key) ? d.objectives.remove(key) : d.objectives.add(key)),
              ),
            ),
        ],
      );

  Widget _budgetStep() => ListView(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        children: [
          for (var i = 0; i < budgets.length; i++)
            Padding(
              padding: const EdgeInsets.only(bottom: Sp.sm),
              child: _SelectTile(
                icon: Icons.account_balance_wallet_outlined,
                label: budgets[i].$1,
                selected: _budgetIndex == i,
                onTap: () => setState(() {
                  _budgetIndex = i;
                  d.budgetMin = budgets[i].$2;
                  d.budgetMax = budgets[i].$3;
                }),
              ),
            ),
        ],
      );

  Widget _locationStep() => SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
        child: Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
          for (final (slug, name) in locations)
            FilterChip(
              label: Text(name),
              selected: d.locations.contains(slug),
              onSelected: (s) => setState(() => s ? d.locations.add(slug) : d.locations.remove(slug)),
            ),
          FilterChip(
            label: const Text('Other locations'),
            selected: d.locations.contains('other'),
            onSelected: (s) => setState(() => s ? d.locations.add('other') : d.locations.remove('other')),
          ),
        ]),
      );
}

class _SelectTile extends StatelessWidget {
  const _SelectTile({required this.icon, required this.label, required this.selected, required this.onTap});
  final IconData icon;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme.primary;
    return Material(
      color: selected ? c.withValues(alpha: .08) : context.aq.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: selected ? c : context.aq.line, width: selected ? 1.5 : 1),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(Sp.lg),
          child: Row(children: [
            Icon(icon, color: selected ? c : context.aq.textMuted),
            const SizedBox(width: Sp.md),
            Expanded(child: Text(label, style: context.text.titleMedium)),
            Icon(selected ? Icons.check_circle_rounded : Icons.circle_outlined, color: selected ? c : context.aq.line),
          ]),
        ),
      ),
    );
  }
}

/// Screen 8 – explains permissions before any system prompt is shown.
class PermissionsScreen extends StatelessWidget {
  const PermissionsScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(),
        body: ListView(padding: const EdgeInsets.all(Sp.xl), children: [
          Text('Stay informed, your way', style: context.text.headlineSmall),
          const SizedBox(height: Sp.sm),
          Text('We only ask for permissions when a feature needs them.',
              style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
          const SizedBox(height: Sp.xl),
          _perm(context, Icons.notifications_outlined, 'Notifications',
              'Verified price changes, new matching properties and project updates you choose in Alerts.'),
          _perm(context, Icons.my_location_rounded, 'Location (optional)',
              'Only used to centre the map near you. Never stored or shared.'),
          const SizedBox(height: Sp.xl),
          FilledButton(onPressed: () => context.go('/home'), child: const Text('Continue')),
        ]),
      );

  Widget _perm(BuildContext context, IconData icon, String title, String body) => Padding(
        padding: const EdgeInsets.only(bottom: Sp.lg),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icon, color: context.aq.accent),
          const SizedBox(width: Sp.md),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: context.text.titleMedium),
              Text(body, style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
            ]),
          ),
        ]),
      );
}

String countryName(String? code) => countries.firstWhere((c) => c.$1 == code, orElse: () => (code ?? '', code ?? '—')).$2;
String objectiveLabel(String key) => objectives.firstWhere((o) => o.$1 == key, orElse: () => (key, titleCase(key), Icons.circle)).$2;
