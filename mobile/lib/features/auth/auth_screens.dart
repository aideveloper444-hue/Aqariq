import 'dart:async';

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api.dart';
import '../../core/auth.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';

String? validateEmail(String? v) {
  final s = v?.trim() ?? '';
  if (s.isEmpty) return 'Email is required';
  if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(s)) return 'Enter a valid email';
  return null;
}

String? validatePassword(String? v) {
  final s = v ?? '';
  if (s.length < 10) return 'At least 10 characters';
  final classes = [RegExp(r'[a-z]'), RegExp(r'[A-Z]'), RegExp(r'\d'), RegExp(r'[^A-Za-z0-9]')].where((r) => r.hasMatch(s)).length;
  if (classes < 3) return 'Use 3 of: lowercase, uppercase, number, symbol';
  return null;
}

class _AuthScaffold extends StatelessWidget {
  const _AuthScaffold({required this.title, required this.subtitle, required this.child});
  final String title;
  final String subtitle;
  final Widget child;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(),
        body: SafeArea(
          child: ListView(padding: const EdgeInsets.fromLTRB(Sp.xl, 0, Sp.xl, Sp.xl), children: [
            const Align(alignment: Alignment.centerLeft, child: LogoMark(size: 44)),
            const SizedBox(height: Sp.lg),
            Text(title, style: context.text.headlineMedium),
            const SizedBox(height: Sp.sm),
            Text(subtitle, style: context.text.bodyMedium!.copyWith(color: context.aq.textMuted)),
            const SizedBox(height: Sp.xl),
            child,
          ]),
        ),
      );
}

/// Screen 7 – Account creation.
class SignUpScreen extends ConsumerStatefulWidget {
  const SignUpScreen({super.key});
  @override
  ConsumerState<SignUpScreen> createState() => _SignUpScreenState();
}

class _SignUpScreenState extends ConsumerState<SignUpScreen> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController(), _email = TextEditingController(), _phone = TextEditingController(), _pw = TextEditingController();
  String _code = '+971';
  bool _terms = false, _marketing = false, _busy = false, _obscure = true;

  @override
  void dispose() {
    for (final c in [_name, _email, _phone, _pw]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    if (!_terms) {
      showMessage(context, 'Please accept the Terms and Privacy Policy', error: true);
      return;
    }
    setState(() => _busy = true);
    final email = _email.text.trim();
    final ok = await runAction(context, () async {
      await ref.read(authProvider.notifier).register(
            fullName: _name.text.trim(), email: email, password: _pw.text,
            phoneCode: _code, phone: _phone.text.trim(), marketing: _marketing);
      return true;
    });
    if (!mounted) return;
    setState(() => _busy = false);
    if (ok == true) context.push('/verify?email=${Uri.encodeComponent(email)}');
  }

  @override
  Widget build(BuildContext context) => _AuthScaffold(
        title: 'Create your account',
        subtitle: 'Save properties, track your portfolio and ask the AI analyst.',
        child: Form(
          key: _form,
          child: AutofillGroup(
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              TextFormField(
                controller: _name,
                decoration: const InputDecoration(labelText: 'Full name'),
                textCapitalization: TextCapitalization.words,
                autofillHints: const [AutofillHints.name],
                validator: (v) => (v?.trim().isEmpty ?? true) ? 'Name is required' : null,
              ),
              const SizedBox(height: Sp.md),
              TextFormField(
                controller: _email,
                decoration: const InputDecoration(labelText: 'Email'),
                keyboardType: TextInputType.emailAddress,
                autofillHints: const [AutofillHints.email],
                validator: validateEmail,
              ),
              const SizedBox(height: Sp.md),
              Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                SizedBox(
                  width: 110,
                  child: DropdownButtonFormField<String>(
                    initialValue: _code,
                    decoration: const InputDecoration(labelText: 'Code'),
                    items: const ['+971', '+966', '+44', '+91', '+1', '+49', '+33', '+7', '+86', '+92', '+20', '+965', '+974']
                        .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                        .toList(),
                    onChanged: (v) => setState(() => _code = v!),
                  ),
                ),
                const SizedBox(width: Sp.sm),
                Expanded(
                  child: TextFormField(
                    controller: _phone,
                    decoration: const InputDecoration(labelText: 'Mobile (optional)'),
                    keyboardType: TextInputType.phone,
                    inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(15)],
                    validator: (v) => (v != null && v.isNotEmpty && v.length < 6) ? 'Enter a valid number' : null,
                  ),
                ),
              ]),
              const SizedBox(height: Sp.md),
              TextFormField(
                controller: _pw,
                obscureText: _obscure,
                autofillHints: const [AutofillHints.newPassword],
                decoration: InputDecoration(
                  labelText: 'Password',
                  helperText: '10+ characters with 3 of: lowercase, uppercase, number, symbol',
                  suffixIcon: IconButton(
                    icon: Icon(_obscure ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                    onPressed: () => setState(() => _obscure = !_obscure),
                  ),
                ),
                validator: validatePassword,
              ),
              const SizedBox(height: Sp.md),
              CheckboxListTile(
                value: _terms,
                onChanged: (v) => setState(() => _terms = v!),
                contentPadding: EdgeInsets.zero,
                controlAffinity: ListTileControlAffinity.leading,
                title: Text.rich(TextSpan(text: 'I agree to the ', children: [
                  TextSpan(
                    text: 'Terms and Privacy Policy',
                    style: TextStyle(color: Theme.of(context).colorScheme.primary, fontWeight: FontWeight.w600),
                    recognizer: TapGestureRecognizer()..onTap = () => showMessage(context, 'Opens the published policy'),
                  ),
                ]), style: context.text.bodyMedium),
              ),
              CheckboxListTile(
                value: _marketing,
                onChanged: (v) => setState(() => _marketing = v!),
                contentPadding: EdgeInsets.zero,
                controlAffinity: ListTileControlAffinity.leading,
                title: Text('Send me market reports and product updates (optional)', style: context.text.bodyMedium),
              ),
              const SizedBox(height: Sp.lg),
              FilledButton(
                onPressed: _busy ? null : _submit,
                child: _busy ? const _Spinner() : const Text('Create account'),
              ),
              const SizedBox(height: Sp.md),
              TextButton(onPressed: () => context.go('/signin'), child: const Text('I already have an account')),
            ]),
          ),
        ),
      );
}

class _Spinner extends StatelessWidget {
  const _Spinner();
  @override
  Widget build(BuildContext context) =>
      const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white));
}

/// OTP verification.
class VerifyEmailScreen extends ConsumerStatefulWidget {
  const VerifyEmailScreen({super.key, required this.email});
  final String email;
  @override
  ConsumerState<VerifyEmailScreen> createState() => _VerifyEmailScreenState();
}

class _VerifyEmailScreenState extends ConsumerState<VerifyEmailScreen> {
  final _code = TextEditingController();
  bool _busy = false;
  int _cooldown = 30;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _startCooldown();
  }

  void _startCooldown() {
    _cooldown = 30;
    _timer?.cancel();
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) return;
      setState(() => _cooldown--);
      if (_cooldown <= 0) t.cancel();
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _code.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    if (_code.text.length != 6) return;
    setState(() => _busy = true);
    final ok = await runAction(context, () async {
      await ref.read(authProvider.notifier).verifyEmail(widget.email, _code.text);
      return true;
    });
    if (!mounted) return;
    setState(() => _busy = false);
    if (ok == true) context.go('/permissions');
  }

  @override
  Widget build(BuildContext context) => _AuthScaffold(
        title: 'Verify your email',
        subtitle: 'Enter the 6-digit code we sent to ${widget.email}. It expires in 10 minutes.',
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          TextField(
            controller: _code,
            autofocus: true,
            textAlign: TextAlign.center,
            keyboardType: TextInputType.number,
            autofillHints: const [AutofillHints.oneTimeCode],
            inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(6)],
            style: context.text.headlineMedium!.copyWith(letterSpacing: 12),
            decoration: const InputDecoration(hintText: '••••••'),
            onChanged: (v) => v.length == 6 ? _verify() : null,
          ),
          const SizedBox(height: Sp.lg),
          FilledButton(onPressed: _busy ? null : _verify, child: _busy ? const _Spinner() : const Text('Verify')),
          const SizedBox(height: Sp.sm),
          TextButton(
            onPressed: _cooldown > 0
                ? null
                : () async {
                    await runAction(context, () => ref.read(authProvider.notifier).resendCode(widget.email),
                        success: 'A new code has been sent');
                    if (mounted) setState(_startCooldown);
                  },
            child: Text(_cooldown > 0 ? 'Resend code in ${_cooldown}s' : 'Resend code'),
          ),
        ]),
      );
}

class SignInScreen extends ConsumerStatefulWidget {
  const SignInScreen({super.key});
  @override
  ConsumerState<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends ConsumerState<SignInScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController(), _pw = TextEditingController();
  bool _busy = false, _obscure = true;

  @override
  void dispose() {
    _email.dispose();
    _pw.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _busy = true);
    try {
      await ref.read(authProvider.notifier).signIn(_email.text.trim(), _pw.text);
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.code == 'email_unverified') {
        await ref.read(authProvider.notifier).resendCode(_email.text.trim());
        if (mounted) context.push('/verify?email=${Uri.encodeComponent(_email.text.trim())}');
      } else {
        showMessage(context, e.message, error: true);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => _AuthScaffold(
        title: 'Welcome back',
        subtitle: 'Sign in to continue your research.',
        child: Form(
          key: _form,
          child: AutofillGroup(
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              TextFormField(
                controller: _email,
                decoration: const InputDecoration(labelText: 'Email'),
                keyboardType: TextInputType.emailAddress,
                autofillHints: const [AutofillHints.email],
                validator: validateEmail,
              ),
              const SizedBox(height: Sp.md),
              TextFormField(
                controller: _pw,
                obscureText: _obscure,
                autofillHints: const [AutofillHints.password],
                decoration: InputDecoration(
                  labelText: 'Password',
                  suffixIcon: IconButton(
                    icon: Icon(_obscure ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                    onPressed: () => setState(() => _obscure = !_obscure),
                  ),
                ),
                validator: (v) => (v?.isEmpty ?? true) ? 'Password is required' : null,
                onFieldSubmitted: (_) => _submit(),
              ),
              Align(
                alignment: Alignment.centerRight,
                child: TextButton(onPressed: () => context.push('/forgot'), child: const Text('Forgot password?')),
              ),
              const SizedBox(height: Sp.sm),
              FilledButton(onPressed: _busy ? null : _submit, child: _busy ? const _Spinner() : const Text('Sign in')),
              const SizedBox(height: Sp.md),
              TextButton(onPressed: () => context.go('/onboarding'), child: const Text('New to Aqariq? Get started')),
            ]),
          ),
        ),
      );
}

class ForgotPasswordScreen extends ConsumerStatefulWidget {
  const ForgotPasswordScreen({super.key});
  @override
  ConsumerState<ForgotPasswordScreen> createState() => _ForgotPasswordScreenState();
}

class _ForgotPasswordScreenState extends ConsumerState<ForgotPasswordScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController(), _code = TextEditingController(), _pw = TextEditingController();
  bool _sent = false, _busy = false;

  @override
  void dispose() {
    _email.dispose();
    _code.dispose();
    _pw.dispose();
    super.dispose();
  }

  Future<void> _go() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _busy = true);
    final auth = ref.read(authProvider.notifier);
    if (!_sent) {
      final ok = await runAction(context, () async {
        await auth.forgotPassword(_email.text.trim());
        return true;
      });
      if (ok == true) setState(() => _sent = true);
    } else {
      final ok = await runAction(context, () async {
        await auth.resetPassword(_email.text.trim(), _code.text, _pw.text);
        return true;
      }, success: 'Password updated. Please sign in.');
      if (ok == true && mounted) context.go('/signin');
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) => _AuthScaffold(
        title: 'Reset password',
        subtitle: _sent
            ? 'If an account exists for ${_email.text.trim()}, we sent a 6-digit code.'
            : 'Enter your email and we\'ll send you a reset code.',
        child: Form(
          key: _form,
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            TextFormField(
              controller: _email,
              enabled: !_sent,
              decoration: const InputDecoration(labelText: 'Email'),
              keyboardType: TextInputType.emailAddress,
              validator: validateEmail,
            ),
            if (_sent) ...[
              const SizedBox(height: Sp.md),
              TextFormField(
                controller: _code,
                decoration: const InputDecoration(labelText: '6-digit code'),
                keyboardType: TextInputType.number,
                inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(6)],
                validator: (v) => v?.length == 6 ? null : 'Enter the 6-digit code',
              ),
              const SizedBox(height: Sp.md),
              TextFormField(
                controller: _pw,
                obscureText: true,
                decoration: const InputDecoration(labelText: 'New password'),
                validator: validatePassword,
              ),
            ],
            const SizedBox(height: Sp.lg),
            FilledButton(onPressed: _busy ? null : _go, child: _busy ? const _Spinner() : Text(_sent ? 'Set new password' : 'Send code')),
          ]),
        ),
      );
}
