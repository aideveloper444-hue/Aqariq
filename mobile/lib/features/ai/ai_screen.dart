import 'package:flutter/material.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/property_card.dart';

final aiSessionsProvider = FutureProvider.autoDispose((ref) => ref.watch(apiProvider).get<List>('/ai/sessions'));
final aiSuggestionsProvider = FutureProvider((ref) => ref.watch(apiProvider).get<List>('/ai/suggestions'));

class AiScreen extends ConsumerStatefulWidget {
  const AiScreen({super.key, this.prefill = const {}});
  final Map<String, String> prefill;
  @override
  ConsumerState<AiScreen> createState() => _AiScreenState();
}

class _AiScreenState extends ConsumerState<AiScreen> {
  final _input = TextEditingController();
  final _scroll = ScrollController();
  final _messages = <Map<String, dynamic>>[];
  String? _sessionId;
  List<String> _contextProperties = [];
  bool _sending = false;
  String? _lastPrefill;
  int? _remaining;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _applyPrefill());
  }

  @override
  void didUpdateWidget(covariant AiScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    _applyPrefill();
  }

  void _applyPrefill() {
    final p = widget.prefill;
    final key = p.toString();
    if (p.isEmpty || key == _lastPrefill) return;
    _lastPrefill = key;
    if (p['session'] != null) {
      _openSession(p['session']!);
      return;
    }
    if (p['q'] != null) {
      _newChat();
      _contextProperties = [if (p['property'] != null) p['property']!];
      _send(p['q']!);
    }
  }

  @override
  void dispose() {
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _newChat() => setState(() {
        _messages.clear();
        _sessionId = null;
        _contextProperties = [];
      });

  Future<void> _openSession(String id) async {
    try {
      final s = await ref.read(apiProvider).get<Map<String, dynamic>>('/ai/sessions/$id');
      setState(() {
        _sessionId = id;
        _messages
          ..clear()
          ..addAll((s['messages'] as List).cast<Map<String, dynamic>>());
      });
      _toBottom();
    } on ApiException catch (e) {
      if (mounted) showMessage(context, e.message, error: true);
    }
  }

  void _toBottom() => WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_scroll.hasClients) {
          _scroll.animateTo(_scroll.position.maxScrollExtent, duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
        }
      });

  Future<void> _send(String text) async {
    final msg = text.trim();
    if (msg.isEmpty || _sending) return;
    _input.clear();
    setState(() {
      _sending = true;
      _messages.add({'role': 'user', 'content': msg});
    });
    _toBottom();
    try {
      final r = await ref.read(apiProvider).post<Map<String, dynamic>>('/ai/chat', {
        'message': msg,
        if (_sessionId != null) 'session_id': _sessionId,
        if (_contextProperties.isNotEmpty) 'property_ids': _contextProperties,
      });
      setState(() {
        _sessionId = r['session_id'];
        _remaining = r['remaining_today'];
        _messages.add(r['message'] as Map<String, dynamic>);
      });
      ref.invalidate(aiSessionsProvider);
    } on ApiException catch (e) {
      setState(() => _messages.add({
            'role': 'assistant',
            'status': e.needsUpgrade ? 'limit' : 'error',
            'content': e.message,
            'retry': msg,
          }));
    } finally {
      if (mounted) setState(() => _sending = false);
      _toBottom();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('AI Analyst'),
        leading: Builder(
          builder: (c) => IconButton(tooltip: 'Conversation history', icon: const Icon(Icons.history_rounded), onPressed: () => Scaffold.of(c).openDrawer()),
        ),
        actions: [IconButton(tooltip: 'New conversation', icon: const Icon(Icons.add_comment_outlined), onPressed: _newChat)],
      ),
      drawer: _HistoryDrawer(onOpen: (id) {
        Navigator.pop(context);
        _openSession(id);
      }),
      body: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 880), child: Column(children: [
        Expanded(
          child: _messages.isEmpty
              ? _Intro(onPick: _send)
              : ListView.builder(
                  controller: _scroll,
                  padding: const EdgeInsets.fromLTRB(Sp.lg, Sp.sm, Sp.lg, Sp.lg),
                  itemCount: _messages.length + (_sending ? 1 : 0),
                  itemBuilder: (_, i) {
                    if (i == _messages.length) return const _Thinking();
                    final m = _messages[i];
                    return m['role'] == 'user'
                        ? _UserBubble(m['content'])
                        : _AssistantMessage(m, onRetry: m['retry'] != null ? () => _send(m['retry']) : null);
                  },
                ),
        ),
        if (_contextProperties.isNotEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: Sp.lg),
            child: Align(
              alignment: Alignment.centerLeft,
              child: InputChip(
                avatar: const Icon(Icons.home_work_outlined, size: 16),
                label: Text('${_contextProperties.length} property in context'),
                onDeleted: () => setState(() => _contextProperties = []),
              ),
            ),
          ),
        _Composer(controller: _input, sending: _sending, onSend: () => _send(_input.text), remaining: _remaining),
      ]))),
    );
  }
}

class _Intro extends ConsumerWidget {
  const _Intro({required this.onPick});
  final void Function(String) onPick;
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(aiSuggestionsProvider).value ?? const [];
    return ListView(padding: const EdgeInsets.all(Sp.xl), children: [
      const SizedBox(height: Sp.lg),
      Center(
        child: Container(
          padding: const EdgeInsets.all(Sp.lg),
          decoration: const BoxDecoration(color: AqColors.navy, shape: BoxShape.circle),
          child: const Icon(Icons.auto_awesome_rounded, color: AqColors.gold, size: 32),
        ),
      ),
      const SizedBox(height: Sp.lg),
      Text('Your Personal AI Real Estate Investment Analyst.', style: context.text.headlineSmall, textAlign: TextAlign.center),
      const SizedBox(height: Sp.sm),
      Text('Ask anything about Dubai real estate investments.',
          style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted), textAlign: TextAlign.center),
      const SizedBox(height: Sp.xl),
      Wrap(spacing: Sp.sm, runSpacing: Sp.sm, alignment: WrapAlignment.center, children: [
        for (final q in s) ActionChip(label: Text(q as String), onPressed: () => onPick(q)),
      ]),
      const SizedBox(height: Sp.xl),
      Text(
        'Answers use Aqariq platform data and the calculation engine, with sources shown. '
        'Research only — not financial advice.',
        style: context.text.bodySmall!.copyWith(color: context.aq.textMuted),
        textAlign: TextAlign.center,
      ),
    ]);
  }
}

class _UserBubble extends StatelessWidget {
  const _UserBubble(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Align(
        alignment: Alignment.centerRight,
        child: Container(
          margin: const EdgeInsets.only(top: Sp.md, left: 48),
          padding: const EdgeInsets.symmetric(horizontal: Sp.lg, vertical: Sp.md),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.primary,
            borderRadius: const BorderRadius.only(
              topLeft: Radius.circular(14), topRight: Radius.circular(14), bottomLeft: Radius.circular(14), bottomRight: Radius.circular(4)),
          ),
          child: Text(text, style: context.text.bodyMedium!.copyWith(color: Theme.of(context).colorScheme.onPrimary)),
        ),
      );
}

class _Thinking extends StatelessWidget {
  const _Thinking();
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: Sp.lg),
        child: Row(children: [
          const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)),
          const SizedBox(width: Sp.md),
          Text('Analysing platform data…', style: context.text.bodySmall!.copyWith(color: context.aq.textMuted)),
        ]),
      );
}

class _AssistantMessage extends ConsumerWidget {
  const _AssistantMessage(this.m, {this.onRetry});
  final Map<String, dynamic> m;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = context.aq;
    final status = m['status'] as String? ?? 'ok';
    if (status == 'error' || status == 'limit') {
      return Padding(
        padding: const EdgeInsets.only(top: Sp.md),
        child: Card(
          color: t.negative.withValues(alpha: .06),
          child: Padding(
            padding: const EdgeInsets.all(Sp.lg),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(m['content'], style: context.text.bodyMedium),
              const SizedBox(height: Sp.sm),
              if (status == 'limit')
                FilledButton(onPressed: () => context.push('/plans'), child: const Text('Upgrade plan'))
              else if (onRetry != null)
                OutlinedButton(onPressed: onRetry, child: const Text('Try again')),
            ]),
          ),
        ),
      );
    }
    final sources = (m['sources'] as List?) ?? [];
    final props = (m['properties'] as List?)?.cast<Map<String, dynamic>>() ?? [];
    return Padding(
      padding: const EdgeInsets.only(top: Sp.md, right: Sp.lg),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          const Icon(Icons.auto_awesome_rounded, size: 16, color: AqColors.gold),
          const SizedBox(width: 6),
          Text('Aqariq Analyst', style: context.text.labelMedium!.copyWith(color: t.textMuted)),
        ]),
        const SizedBox(height: Sp.sm),
        MarkdownBody(
          data: m['content'] as String,
          selectable: true,
          styleSheet: MarkdownStyleSheet.fromTheme(Theme.of(context)).copyWith(
            p: context.text.bodyMedium,
            tableBorder: TableBorder.all(color: t.line),
            tableCellsPadding: const EdgeInsets.all(6),
          ),
        ),
        if (props.isNotEmpty) ...[
          const SizedBox(height: Sp.md),
          for (final p in props.take(4))
            Padding(padding: const EdgeInsets.only(bottom: Sp.sm), child: PropertyListTile(p)),
        ],
        if (sources.isNotEmpty)
          Theme(
            data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
            child: ExpansionTile(
              tilePadding: EdgeInsets.zero,
              dense: true,
              leading: const Icon(Icons.fact_check_outlined, size: 18),
              title: Text('${sources.length} source${sources.length == 1 ? '' : 's'}', style: context.text.labelMedium),
              children: [SourceFootnote(sources)],
            ),
          ),
        if (m['id'] != null)
          Row(children: [
            IconButton(
              tooltip: 'Helpful',
              visualDensity: VisualDensity.compact,
              icon: Icon(m['feedback'] == 1 ? Icons.thumb_up_alt_rounded : Icons.thumb_up_alt_outlined, size: 18),
              onPressed: () => _feedback(context, ref, 1),
            ),
            IconButton(
              tooltip: 'Not helpful',
              visualDensity: VisualDensity.compact,
              icon: Icon(m['feedback'] == -1 ? Icons.thumb_down_alt_rounded : Icons.thumb_down_alt_outlined, size: 18),
              onPressed: () => _feedback(context, ref, -1),
            ),
            TextButton.icon(
              icon: const Icon(Icons.flag_outlined, size: 16),
              label: const Text('Report'),
              onPressed: () => context.push('/support', extra: {'category': 'ai_response', 'related_id': m['id']}),
            ),
          ]),
      ]),
    );
  }

  Future<void> _feedback(BuildContext context, WidgetRef ref, int rating) async {
    final ok = await runAction(context, () async {
      await ref.read(apiProvider).post('/ai/messages/${m['id']}/feedback', {'rating': rating});
      return true;
    }, success: 'Thanks for the feedback');
    if (ok == true) m['feedback'] = rating;
  }
}

class _Composer extends StatelessWidget {
  const _Composer({required this.controller, required this.sending, required this.onSend, this.remaining});
  final TextEditingController controller;
  final bool sending;
  final VoidCallback onSend;
  final int? remaining;

  @override
  Widget build(BuildContext context) => Container(
        decoration: BoxDecoration(color: context.aq.surface, border: Border(top: BorderSide(color: context.aq.line))),
        padding: const EdgeInsets.fromLTRB(Sp.md, Sp.sm, Sp.md, Sp.sm),
        child: SafeArea(
          top: false,
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
              Expanded(
                child: TextField(
                  controller: controller,
                  minLines: 1,
                  maxLines: 5,
                  maxLength: 4000,
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) => onSend(),
                  decoration: const InputDecoration(hintText: 'Ask about properties, areas or returns…', counterText: ''),
                ),
              ),
              const SizedBox(width: Sp.sm),
              IconButton(
                tooltip: 'Voice input (coming soon)',
                onPressed: null,
                icon: const Icon(Icons.mic_none_rounded),
              ),
              IconButton.filled(
                tooltip: 'Send',
                style: IconButton.styleFrom(minimumSize: const Size(48, 48)),
                onPressed: sending ? null : onSend,
                icon: const Icon(Icons.arrow_upward_rounded),
              ),
            ]),
            if (remaining != null)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text('$remaining questions left today', style: context.text.labelSmall!.copyWith(color: context.aq.textMuted)),
              ),
          ]),
        ),
      );
}

class _HistoryDrawer extends ConsumerWidget {
  const _HistoryDrawer({required this.onOpen});
  final void Function(String id) onOpen;
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(aiSessionsProvider);
    return Drawer(
      child: SafeArea(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Padding(padding: const EdgeInsets.all(Sp.lg), child: Text('Conversations', style: context.text.titleLarge)),
          Expanded(
            child: AsyncView(s, data: (list) {
              if (list.isEmpty) return const EmptyState(icon: Icons.forum_outlined, title: 'No conversations yet');
              return ListView(children: [
                for (final c in list)
                  Dismissible(
                    key: ValueKey(c['id']),
                    direction: DismissDirection.endToStart,
                    background: Container(color: context.aq.negative, alignment: Alignment.centerRight,
                        padding: const EdgeInsets.only(right: Sp.lg), child: const Icon(Icons.delete_outline, color: Colors.white)),
                    onDismissed: (_) async {
                      await runAction(context, () => ref.read(apiProvider).delete('/ai/sessions/${c['id']}'));
                      ref.invalidate(aiSessionsProvider);
                    },
                    child: ListTile(
                      leading: const Icon(Icons.chat_bubble_outline_rounded),
                      title: Text(c['title'], maxLines: 1, overflow: TextOverflow.ellipsis),
                      onTap: () => onOpen(c['id']),
                    ),
                  ),
              ]);
            }),
          ),
        ]),
      ),
    );
  }
}
