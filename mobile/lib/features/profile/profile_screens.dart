import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/auth.dart';
import '../../core/format.dart';
import '../../core/settings.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import '../onboarding/onboarding_screens.dart';
import '../subscription/subscription_screens.dart' show subscriptionProvider;

final _prefsProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<Map<String, dynamic>>('/me/preferences'));

/// Screen 31 – User profile.
class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authProvider);
    final prefs = ref.watch(_prefsProvider);
    final sub = ref.watch(subscriptionProvider).value;
    final u = auth.user ?? {};
    return Scaffold(
      appBar: AppBar(
        title: const Text('Profile'),
        actions: [IconButton(tooltip: 'Settings', icon: const Icon(Icons.settings_outlined), onPressed: () => context.push('/settings'))],
      ),
      body: ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
        Padding(
          padding: const EdgeInsets.all(Sp.lg),
          child: Row(children: [
            CircleAvatar(
              radius: 30,
              backgroundColor: AqColors.navy,
              child: Text(auth.firstName.isEmpty ? '?' : auth.firstName[0].toUpperCase(),
                  style: const TextStyle(color: AqColors.gold, fontSize: 24, fontWeight: FontWeight.w700)),
            ),
            const SizedBox(width: Sp.lg),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(u['full_name'] ?? '', style: context.text.titleLarge),
                Text(u['email'] ?? '', style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
              ]),
            ),
            IconButton(tooltip: 'Edit', icon: const Icon(Icons.edit_outlined), onPressed: () => _editProfile(context, ref, u)),
          ]),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
          child: Card(
            child: ListTile(
              leading: Icon(Icons.workspace_premium_rounded, color: context.aq.premium),
              title: Text('${sub?['plan']?['name'] ?? 'Free'} plan'),
              subtitle: Text(sub?['current_period_end'] != null ? 'Renews ${shortDate(sub!['current_period_end'])}' : 'Upgrade for advanced analysis'),
              trailing: const Icon(Icons.chevron_right_rounded),
              onTap: () => context.push('/subscription'),
            ),
          ),
        ),
        SectionHeader('Investment preferences', action: 'Edit', onAction: () async {
          final p = prefs.value;
          if (p == null) return;
          final saved = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, useSafeArea: true,
              builder: (_) => _PreferencesSheet(initial: p));
          if (saved == true) ref.invalidate(_prefsProvider);
        }),
        AsyncView(prefs, onRetry: () => ref.invalidate(_prefsProvider), data: (p) => Padding(
              padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(Sp.lg),
                  child: Column(children: [
                    KeyValueRow('Country', countryName(p['country'])),
                    KeyValueRow('Budget', p['budget_min'] == null && p['budget_max'] == null
                        ? 'Not set'
                        : '${p['budget_min'] == null ? 'Up to' : aed(p['budget_min'], compact: true)}${p['budget_max'] == null ? '+' : ' – ${aed(p['budget_max'], compact: true)}'}'),
                    KeyValueRow('Objectives', (p['objectives'] as List).isEmpty ? 'Not set' : '${(p['objectives'] as List).length} selected'),
                    KeyValueRow('Saved locations', (p['locations'] as List).isEmpty ? 'Not set' : '${(p['locations'] as List).length} areas'),
                    KeyValueRow('Currency', p['currency']),
                  ]),
                ),
              ),
            )),
        const SizedBox(height: Sp.lg),
        _NavTile(Icons.bookmark_border_rounded, 'Watchlist', '/watchlist'),
        _NavTile(Icons.notifications_active_outlined, 'Alerts', '/alerts'),
        _NavTile(Icons.insights_rounded, 'Market intelligence', '/market'),
        _NavTile(Icons.calculate_outlined, 'Investment calculator', '/calculator'),
        _NavTile(Icons.support_agent_rounded, 'Help & support', '/support'),
        Padding(
          padding: const EdgeInsets.all(Sp.lg),
          child: OutlinedButton.icon(
            icon: const Icon(Icons.logout_rounded),
            label: const Text('Sign out'),
            onPressed: () => ref.read(authProvider.notifier).signOut(),
          ),
        ),
      ]),
    );
  }

  Future<void> _editProfile(BuildContext context, WidgetRef ref, Map u) async {
    final name = TextEditingController(text: u['full_name']);
    final phone = TextEditingController(text: u['phone'] ?? '');
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Edit profile'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: name, decoration: const InputDecoration(labelText: 'Full name')),
          const SizedBox(height: Sp.md),
          TextField(controller: phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Mobile number')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    await runAction(context, () => ref.read(apiProvider).patch('/me', {
          'full_name': name.text.trim(),
          if (phone.text.trim().isNotEmpty) 'phone': phone.text.trim(),
          if (phone.text.trim().isNotEmpty && u['phone_country_code'] == null) 'phone_country_code': '+971',
        }), success: 'Profile updated');
    await ref.read(authProvider.notifier).refreshUser();
  }
}

class _NavTile extends StatelessWidget {
  const _NavTile(this.icon, this.label, this.route);
  final IconData icon;
  final String label, route;
  @override
  Widget build(BuildContext context) => ListTile(
        leading: Icon(icon),
        title: Text(label),
        trailing: const Icon(Icons.chevron_right_rounded),
        onTap: () => context.push(route),
      );
}

class _PreferencesSheet extends ConsumerStatefulWidget {
  const _PreferencesSheet({required this.initial});
  final Map<String, dynamic> initial;
  @override
  ConsumerState<_PreferencesSheet> createState() => _PreferencesSheetState();
}

class _PreferencesSheetState extends ConsumerState<_PreferencesSheet> {
  late String? _country = widget.initial['country'];
  late final Set<String> _obj = {...(widget.initial['objectives'] as List).cast<String>()};
  late final Set<String> _loc = {...(widget.initial['locations'] as List).cast<String>()};
  late int? _budget = budgets.indexWhere((b) => b.$2 == toNum(widget.initial['budget_min']) && b.$3 == toNum(widget.initial['budget_max']));
  late String _currency = widget.initial['currency'] ?? 'AED';

  @override
  Widget build(BuildContext context) => Column(children: [
        Expanded(
          child: ListView(padding: const EdgeInsets.symmetric(horizontal: Sp.xl), children: [
            Text('Investment preferences', style: context.text.titleLarge),
            const SizedBox(height: Sp.lg),
            DropdownButtonFormField<String>(
              initialValue: _country,
              decoration: const InputDecoration(labelText: 'Country of residence'),
              items: [for (final (c, n) in countries) DropdownMenuItem(value: c, child: Text(n))],
              onChanged: (v) => setState(() => _country = v),
            ),
            const SizedBox(height: Sp.lg),
            Text('Objectives', style: context.text.labelLarge),
            Wrap(spacing: Sp.sm, children: [
              for (final (k, l, _) in objectives)
                FilterChip(label: Text(l), selected: _obj.contains(k), onSelected: (s) => setState(() => s ? _obj.add(k) : _obj.remove(k))),
            ]),
            const SizedBox(height: Sp.lg),
            Text('Budget', style: context.text.labelLarge),
            Wrap(spacing: Sp.sm, children: [
              for (var i = 0; i < budgets.length; i++)
                ChoiceChip(label: Text(budgets[i].$1), selected: _budget == i, onSelected: (s) => setState(() => _budget = s ? i : null)),
            ]),
            const SizedBox(height: Sp.lg),
            Text('Locations', style: context.text.labelLarge),
            Wrap(spacing: Sp.sm, children: [
              for (final (s, n) in locations)
                FilterChip(label: Text(n), selected: _loc.contains(s), onSelected: (v) => setState(() => v ? _loc.add(s) : _loc.remove(s))),
            ]),
            const SizedBox(height: Sp.lg),
            DropdownButtonFormField<String>(
              initialValue: _currency,
              decoration: const InputDecoration(labelText: 'Display currency'),
              items: [for (final c in ['AED', 'USD', 'EUR', 'GBP', 'INR', 'SAR']) DropdownMenuItem(value: c, child: Text(c))],
              onChanged: (v) => setState(() => _currency = v!),
            ),
            const SizedBox(height: Sp.sm),
            Text('Prices are listed in AED; other currencies are for display preference.',
                style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
          ]),
        ),
        SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: () async {
                  final b = (_budget != null && _budget! >= 0) ? budgets[_budget!] : null;
                  final ok = await runAction(context, () => ref.read(apiProvider).put('/me/preferences', {
                        ...widget.initial,
                        'country': _country,
                        'objectives': _obj.toList(),
                        'locations': _loc.where((l) => l != 'other').toList(),
                        'budget_min': b?.$2,
                        'budget_max': b?.$3,
                        'currency': _currency,
                      }), success: 'Preferences saved');
                  if (ok != null && context.mounted) Navigator.pop(context, true);
                },
                child: const Text('Save'),
              ),
            ),
          ),
        ),
      ]);
}

/// Screen 32 – Settings.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final mode = ref.watch(themeModeProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: ListView(children: [
        const _Group('Appearance'),
        RadioGroup<ThemeMode>(
          groupValue: mode,
          onChanged: (m) => ref.read(themeModeProvider.notifier).set(m!),
          child: const Column(children: [
            RadioListTile(value: ThemeMode.light, title: Text('Light')),
            RadioListTile(value: ThemeMode.dark, title: Text('Dark')),
            RadioListTile(value: ThemeMode.system, title: Text('Match system')),
          ]),
        ),
        const _Group('Language & region'),
        ListTile(
          leading: const Icon(Icons.language_rounded),
          title: const Text('Language'),
          subtitle: const Text('English (Arabic coming soon)'),
          onTap: () => showMessage(context, 'Arabic localisation is planned for a future release.'),
        ),
        ListTile(
          leading: const Icon(Icons.payments_outlined),
          title: const Text('Currency & units'),
          subtitle: const Text('Change in Profile → Investment preferences'),
          onTap: () => context.push('/profile'),
        ),
        const _Group('Notifications'),
        const _NotificationPrefs(),
        const _Group('Security'),
        ListTile(
          leading: const Icon(Icons.lock_outline_rounded),
          title: const Text('Change password'),
          onTap: () => showModalBottomSheet(context: context, isScrollControlled: true, builder: (_) => const _ChangePasswordSheet()),
        ),
        const _Group('Privacy'),
        const _ConsentToggles(),
        ListTile(
          leading: const Icon(Icons.download_outlined),
          title: const Text('Download my data'),
          onTap: () async {
            final d = await runAction(context, () => ref.read(apiProvider).get<Map<String, dynamic>>('/me/export'));
            if (d != null && context.mounted) {
              showDialog(context: context, builder: (_) => AlertDialog(
                    title: const Text('Your data'),
                    content: SingleChildScrollView(child: SelectableText(d.toString())),
                    actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Close'))],
                  ));
            }
          },
        ),
        ListTile(
          leading: Icon(Icons.delete_forever_outlined, color: context.aq.negative),
          title: Text('Request account deletion', style: TextStyle(color: context.aq.negative)),
          onTap: () => _deleteAccount(context, ref),
        ),
        const SizedBox(height: Sp.xl),
        Center(child: Text('Aqariq EstateAI · v1.0.0', style: context.text.bodySmall!.copyWith(color: context.aq.textMuted))),
        const SizedBox(height: Sp.xl),
      ]),
    );
  }

  Future<void> _deleteAccount(BuildContext context, WidgetRef ref) async {
    final pw = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Delete your account?'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Your account is deactivated immediately and your personal data is deleted within 30 days. This cannot be undone.'),
          const SizedBox(height: Sp.md),
          TextField(controller: pw, obscureText: true, decoration: const InputDecoration(labelText: 'Confirm password')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: context.aq.negative),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete account'),
          ),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    final r = await runAction(context, () => ref.read(apiProvider).post('/me/delete-request', {'password': pw.text}));
    if (r != null) {
      await ref.read(apiProvider).tokens.clear();
      ref.invalidate(authProvider);
    }
  }
}

class _Group extends StatelessWidget {
  const _Group(this.title);
  final String title;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.xl, Sp.lg, Sp.sm),
        child: Text(title.toUpperCase(), style: context.text.labelSmall!.copyWith(color: context.aq.textMuted, letterSpacing: 1)),
      );
}

class _NotificationPrefs extends ConsumerWidget {
  const _NotificationPrefs();
  static const kinds = {
    'price_change': 'Verified price changes',
    'new_match': 'New matching properties',
    'developer_announcement': 'Developer announcements',
    'area_report': 'Area market reports',
    'rental_market': 'Rental market changes',
    'system': 'Product and service updates',
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final p = ref.watch(_prefsProvider);
    return p.when(
      loading: () => const Padding(padding: EdgeInsets.all(Sp.lg), child: Skeleton(height: 120)),
      error: (e, _) => ErrorState(e),
      data: (prefs) {
        final np = Map<String, dynamic>.from(prefs['notification_prefs'] as Map? ?? {});
        return Column(children: [
          for (final e in kinds.entries)
            SwitchListTile(
              title: Text(e.value),
              value: np[e.key] != false,
              onChanged: (v) async {
                np[e.key] = v;
                await runAction(context, () => ref.read(apiProvider).put('/me/preferences', {...prefs, 'notification_prefs': np}));
                ref.invalidate(_prefsProvider);
              },
            ),
        ]);
      },
    );
  }
}

final _consentsProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/me/consents'));

class _ConsentToggles extends ConsumerWidget {
  const _ConsentToggles();
  static const types = {
    'marketing': 'Marketing emails',
    'analytics': 'Product analytics',
    'personalisation': 'Personalised recommendations',
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = ref.watch(_consentsProvider).value ?? const [];
    bool granted(String t) => c.any((x) => x['consent_type'] == t && x['granted'] == true);
    return Column(children: [
      for (final e in types.entries)
        SwitchListTile(
          title: Text(e.value),
          value: granted(e.key),
          onChanged: (v) async {
            await runAction(context, () => ref.read(apiProvider).post('/me/consents', {'consent_type': e.key, 'granted': v}));
            ref.invalidate(_consentsProvider);
          },
        ),
    ]);
  }
}

class _ChangePasswordSheet extends ConsumerStatefulWidget {
  const _ChangePasswordSheet();
  @override
  ConsumerState<_ChangePasswordSheet> createState() => _ChangePasswordSheetState();
}

class _ChangePasswordSheetState extends ConsumerState<_ChangePasswordSheet> {
  final _form = GlobalKey<FormState>();
  final _cur = TextEditingController(), _new = TextEditingController();

  @override
  void dispose() {
    _cur.dispose();
    _new.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
        padding: EdgeInsets.fromLTRB(Sp.xl, 0, Sp.xl, Sp.xl + MediaQuery.viewInsetsOf(context).bottom),
        child: Form(
          key: _form,
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text('Change password', style: context.text.titleLarge),
            const SizedBox(height: Sp.lg),
            TextFormField(controller: _cur, obscureText: true, decoration: const InputDecoration(labelText: 'Current password'),
                validator: (v) => (v?.isEmpty ?? true) ? 'Required' : null),
            const SizedBox(height: Sp.md),
            TextFormField(
              controller: _new,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'New password'),
              validator: (v) {
                final s = v ?? '';
                if (s.length < 10) return 'At least 10 characters';
                return null;
              },
            ),
            const SizedBox(height: Sp.lg),
            FilledButton(
              onPressed: () async {
                if (!_form.currentState!.validate()) return;
                final ok = await runAction(context,
                    () => ref.read(apiProvider).post('/auth/change-password', {'current_password': _cur.text, 'new_password': _new.text}),
                    success: 'Password changed. Other devices were signed out.');
                if (ok != null && context.mounted) Navigator.pop(context);
              },
              child: const Text('Update password'),
            ),
          ]),
        ),
      );
}

/// Screen 33 – Support.
class SupportScreen extends ConsumerStatefulWidget {
  const SupportScreen({super.key, this.prefill});
  final Map? prefill;
  @override
  ConsumerState<SupportScreen> createState() => _SupportScreenState();
}

class _SupportScreenState extends ConsumerState<SupportScreen> {
  late final _faqs = ref.read(apiProvider).get<List>('/support/faqs');
  late final _tickets = ref.read(apiProvider).get<List>('/support/tickets');

  @override
  void initState() {
    super.initState();
    if (widget.prefill != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _newTicket(widget.prefill!['category'] as String? ?? 'help',
          relatedType: widget.prefill!['category'] == 'ai_response' ? 'ai_message' : null,
          relatedId: widget.prefill!['related_id'] as String?));
    }
  }

  Future<void> _newTicket(String category, {String? relatedType, String? relatedId}) async {
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (_) => _TicketSheet(category: category, relatedType: relatedType, relatedId: relatedId),
    );
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Help & support')),
        body: ListView(padding: const EdgeInsets.only(bottom: Sp.xxl), children: [
          Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: Wrap(spacing: Sp.sm, runSpacing: Sp.sm, children: [
              ActionChip(avatar: const Icon(Icons.support_agent_rounded, size: 18), label: const Text('Contact support'), onPressed: () => _newTicket('help')),
              ActionChip(avatar: const Icon(Icons.report_outlined, size: 18), label: const Text('Report incorrect property data'), onPressed: () => _newTicket('incorrect_data')),
              ActionChip(avatar: const Icon(Icons.smart_toy_outlined, size: 18), label: const Text('Report AI response'), onPressed: () => _newTicket('ai_response')),
              ActionChip(avatar: const Icon(Icons.gavel_rounded, size: 18), label: const Text('Submit complaint'), onPressed: () => _newTicket('complaint')),
            ]),
          ),
          const SectionHeader('Frequently asked questions'),
          FutureBuilder(
            future: _faqs,
            builder: (_, s) => !s.hasData
                ? const LoadingList(count: 3, height: 48)
                : Column(children: [
                    for (final f in s.data!)
                      ExpansionTile(title: Text(f['q']), childrenPadding: const EdgeInsets.fromLTRB(Sp.lg, 0, Sp.lg, Sp.lg),
                          children: [Text(f['a'], style: context.text.bodyMedium)]),
                  ]),
          ),
          const SectionHeader('Your requests'),
          FutureBuilder(
            future: _tickets,
            builder: (_, s) {
              if (!s.hasData) return const SizedBox.shrink();
              if (s.data!.isEmpty) return const EmptyState(icon: Icons.inbox_outlined, title: 'No requests yet');
              return Column(children: [
                for (final t in s.data!)
                  ListTile(
                    title: Text(t['subject']),
                    subtitle: Text('${titleCase(t['category'])} · ${shortDate(t['created_at'])}${t['resolution'] != null ? '\n${t['resolution']}' : ''}'),
                    trailing: Pill(titleCase(t['status'])),
                  ),
              ]);
            },
          ),
        ]),
      );
}

class _TicketSheet extends ConsumerStatefulWidget {
  const _TicketSheet({required this.category, this.relatedType, this.relatedId});
  final String category;
  final String? relatedType, relatedId;
  @override
  ConsumerState<_TicketSheet> createState() => _TicketSheetState();
}

class _TicketSheetState extends ConsumerState<_TicketSheet> {
  final _subject = TextEditingController(), _body = TextEditingController();

  @override
  void dispose() {
    _subject.dispose();
    _body.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
        padding: EdgeInsets.fromLTRB(Sp.xl, 0, Sp.xl, Sp.xl + MediaQuery.viewInsetsOf(context).bottom),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(titleCase(widget.category), style: context.text.titleLarge),
          const SizedBox(height: Sp.md),
          TextField(controller: _subject, maxLength: 160, decoration: const InputDecoration(labelText: 'Subject')),
          TextField(controller: _body, maxLines: 5, maxLength: 5000, decoration: const InputDecoration(labelText: 'Describe the issue')),
          const SizedBox(height: Sp.md),
          FilledButton(
            onPressed: () async {
              if (_subject.text.trim().length < 3 || _body.text.trim().length < 5) {
                showMessage(context, 'Please add a subject and a short description', error: true);
                return;
              }
              final ok = await runAction(context, () => ref.read(apiProvider).post('/support/tickets', {
                    'category': widget.category,
                    'subject': _subject.text.trim(),
                    'body': _body.text.trim(),
                    'related_type': ?widget.relatedType,
                    'related_id': ?widget.relatedId,
                  }), success: 'Request submitted. We\'ll get back to you.');
              if (ok != null && context.mounted) Navigator.pop(context);
            },
            child: const Text('Submit'),
          ),
        ]),
      );
}
