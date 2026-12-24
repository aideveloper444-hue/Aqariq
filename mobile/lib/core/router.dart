import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/ai/ai_screen.dart';
import '../features/area/area_screen.dart';
import '../features/auth/auth_screens.dart';
import '../features/calculator/calculator_screen.dart';
import '../features/compare/compare_screen.dart';
import '../features/explore/explore_screen.dart';
import '../features/home/home_screen.dart';
import '../features/market/market_screen.dart';
import '../features/onboarding/onboarding_screens.dart';
import '../features/portfolio/portfolio_screens.dart';
import '../features/profile/profile_screens.dart';
import '../features/property/property_screens.dart';
import '../features/subscription/subscription_screens.dart';
import '../features/watchlist/watchlist_screens.dart';
import '../widgets/common.dart';
import 'auth.dart';
import 'responsive.dart';
import 'theme.dart';

const _publicRoutes = {'/splash', '/welcome', '/onboarding', '/signup', '/verify', '/signin', '/forgot'};

class _AuthListenable extends ChangeNotifier {
  _AuthListenable(Ref ref) {
    ref.listen(authProvider, (_, _) => notifyListeners());
  }
}

final routerProvider = Provider<GoRouter>((ref) {
  final listenable = _AuthListenable(ref);
  return GoRouter(
    initialLocation: '/splash',
    refreshListenable: listenable,
    redirect: (context, state) {
      final auth = ref.read(authProvider);
      final loc = state.matchedLocation;
      if (auth.status == AuthStatus.unknown) return loc == '/splash' ? null : '/splash';
      final public = _publicRoutes.contains(loc);
      if (auth.status == AuthStatus.signedOut) return public && loc != '/splash' ? null : '/welcome';
      if (public && loc != '/verify') return '/home';
      return null;
    },
    routes: [
      GoRoute(path: '/splash', builder: (_, _) => const SplashScreen()),
      GoRoute(path: '/welcome', builder: (_, _) => const NarrowPage(child: WelcomeScreen())),
      GoRoute(path: '/onboarding', builder: (_, _) => const NarrowPage(child: OnboardingFlow())),
      GoRoute(path: '/signup', builder: (_, _) => const NarrowPage(child: SignUpScreen())),
      GoRoute(path: '/verify', builder: (_, s) => NarrowPage(child: VerifyEmailScreen(email: s.uri.queryParameters['email'] ?? ''))),
      GoRoute(path: '/signin', builder: (_, _) => const NarrowPage(child: SignInScreen())),
      GoRoute(path: '/forgot', builder: (_, _) => const NarrowPage(child: ForgotPasswordScreen())),
      GoRoute(path: '/permissions', builder: (_, _) => const NarrowPage(child: PermissionsScreen())),
      StatefulShellRoute.indexedStack(
        builder: (context, state, shell) => AppShell(shell: shell),
        branches: [
          StatefulShellBranch(routes: [GoRoute(path: '/home', builder: (_, _) => const HomeScreen())]),
          StatefulShellBranch(routes: [GoRoute(path: '/explore', builder: (_, s) => ExploreScreen(initialQuery: s.uri.queryParameters))]),
          StatefulShellBranch(routes: [GoRoute(path: '/compare', builder: (_, _) => const CompareScreen())]),
          StatefulShellBranch(routes: [GoRoute(path: '/portfolio', builder: (_, _) => const PortfolioScreen())]),
          StatefulShellBranch(routes: [GoRoute(path: '/ai', builder: (_, s) => AiScreen(prefill: s.uri.queryParameters))]),
        ],
      ),
      GoRoute(path: '/property/:id', builder: (_, s) => PropertyDetailScreen(id: s.pathParameters['id']!)),
      GoRoute(path: '/property/:id/analysis', builder: (_, s) => PropertyAnalysisScreen(id: s.pathParameters['id']!)),
      GoRoute(path: '/area/:slug', builder: (_, s) => AreaScreen(slug: s.pathParameters['slug']!)),
      GoRoute(path: '/calculator', builder: (_, s) => CalculatorScreen(params: s.uri.queryParameters)),
      GoRoute(path: '/market', builder: (_, _) => const MarketScreen()),
      GoRoute(path: '/market/compare', builder: (_, _) => const AreaCompareScreen()),
      GoRoute(path: '/reports/:id', builder: (_, s) => ReportScreen(id: s.pathParameters['id']!)),
      GoRoute(path: '/watchlist', builder: (_, _) => const NarrowPage(maxWidth: 760, child: WatchlistScreen())),
      GoRoute(path: '/notifications', builder: (_, _) => const NarrowPage(maxWidth: 760, child: NotificationsScreen())),
      GoRoute(path: '/alerts', builder: (_, _) => const NarrowPage(maxWidth: 760, child: AlertsScreen())),
      GoRoute(path: '/plans', builder: (_, _) => const PlansScreen()),
      GoRoute(path: '/subscription', builder: (_, _) => const NarrowPage(maxWidth: 760, child: ManageSubscriptionScreen())),
      GoRoute(path: '/profile', builder: (_, _) => const NarrowPage(maxWidth: 760, child: ProfileScreen())),
      GoRoute(path: '/settings', builder: (_, _) => const NarrowPage(maxWidth: 760, child: SettingsScreen())),
      GoRoute(path: '/support', builder: (_, s) => NarrowPage(maxWidth: 760, child: SupportScreen(prefill: s.extra as Map?))),
      GoRoute(path: '/portfolio/:pid/add', builder: (_, s) => NarrowPage(maxWidth: 760, child: AddHoldingScreen(portfolioId: s.pathParameters['pid']!))),
      GoRoute(path: '/holding/:id', builder: (_, s) => HoldingPerformanceScreen(id: s.pathParameters['id']!)),
    ],
  );
});

class AppShell extends StatelessWidget {
  const AppShell({super.key, required this.shell});
  final StatefulNavigationShell shell;

  static const _items = [
    (Icons.space_dashboard_outlined, Icons.space_dashboard_rounded, 'Home'),
    (Icons.travel_explore_outlined, Icons.travel_explore_rounded, 'Explore'),
    (Icons.compare_arrows_outlined, Icons.compare_arrows_rounded, 'Compare'),
    (Icons.pie_chart_outline_rounded, Icons.pie_chart_rounded, 'Portfolio'),
    (Icons.auto_awesome_outlined, Icons.auto_awesome_rounded, 'AI Analyst'),
  ];

  void _go(int i) => shell.goBranch(i, initialLocation: i == shell.currentIndex);

  @override
  Widget build(BuildContext context) {
    final width = context.screenWidth;
    if (width >= Bp.expanded) {
      final extended = width >= Bp.large;
      return Scaffold(
        body: Row(children: [
          DecoratedBox(
            decoration: BoxDecoration(border: Border(right: BorderSide(color: context.aq.line))),
            child: NavigationRail(
              extended: extended,
              minExtendedWidth: 220,
              backgroundColor: Theme.of(context).navigationBarTheme.backgroundColor,
              indicatorColor: Theme.of(context).navigationBarTheme.indicatorColor,
              labelType: extended ? NavigationRailLabelType.none : NavigationRailLabelType.all,
              selectedIndex: shell.currentIndex,
              onDestinationSelected: _go,
              leading: Padding(
                padding: const EdgeInsets.symmetric(vertical: Sp.lg),
                child: extended
                    ? const Row(mainAxisSize: MainAxisSize.min, children: [LogoMark(size: 30), SizedBox(width: Sp.sm), Wordmark(size: 15)])
                    : const LogoMark(size: 30),
              ),
              destinations: [
                for (final (icon, selected, label) in _items)
                  NavigationRailDestination(icon: Icon(icon), selectedIcon: Icon(selected), label: Text(label)),
              ],
            ),
          ),
          Expanded(
            child: MediaQuery(
              // Screens inside the shell lay out for the space beside the rail.
              data: MediaQuery.of(context).copyWith(
                  size: Size(width - (extended ? 221 : 81), MediaQuery.sizeOf(context).height)),
              child: RailScope(child: shell),
            ),
          ),
        ]),
      );
    }
    return Scaffold(
      body: shell,
      bottomNavigationBar: DecoratedBox(
        decoration: BoxDecoration(border: Border(top: BorderSide(color: context.aq.line))),
        child: NavigationBar(
          selectedIndex: shell.currentIndex,
          onDestinationSelected: _go,
          destinations: [
            for (final (icon, selected, label) in _items)
              NavigationDestination(icon: Icon(icon), selectedIcon: Icon(selected), label: label),
          ],
        ),
      ),
    );
  }
}
