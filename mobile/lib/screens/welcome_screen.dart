import 'package:flutter/material.dart';

import '../api/api_client.dart';
import '../app.dart';
import '../strings.dart';
import 'messages.dart';

/// Screen 1: language, privacy notice, consent, then email sign-in with a 6-digit code.
class WelcomeScreen extends StatefulWidget {
  const WelcomeScreen({super.key});

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen> {
  final _email = TextEditingController();
  final _code = TextEditingController();
  bool _consent = false;
  bool _codeSent = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _code.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = errorText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _sendCode() => _run(() async {
        await AppScope.read(context).notifier!.api.requestCode(_email.text.trim());
        if (mounted) setState(() => _codeSent = true);
      });

  Future<void> _signIn() => _run(() async {
        final state = AppScope.read(context).notifier!;
        await state.api.verifyCode(
          _email.text.trim(),
          _code.text.trim(),
          consent: _consent,
          language: state.language,
        );
        await state.refreshMe(); // the root then shows profile setup or home
      });

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    final theme = Theme.of(context);
    final canSend = _consent && _email.text.trim().contains('@') && !_busy;
    final canSignIn = _code.text.trim().length == 6 && !_busy;

    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            Text(S.appName, style: theme.textTheme.headlineMedium),
            const SizedBox(height: 8),
            Text(S.welcomeTitle, style: theme.textTheme.titleLarge),
            const SizedBox(height: 8),
            Text(S.welcomeBody),
            const SizedBox(height: 24),
            Text(S.chooseLanguage, style: theme.textTheme.titleMedium),
            const SizedBox(height: 8),
            SegmentedButton<String>(
              key: const Key('language'),
              segments: [
                ButtonSegment(value: 'en', label: Text(S.languageEnglish)),
                ButtonSegment(value: 'ur', label: Text(S.languageUrdu)),
                ButtonSegment(value: 'ur_roman', label: Text(S.languageRoman)),
              ],
              selected: {state.language},
              onSelectionChanged: (value) => state.setLanguage(value.first),
            ),
            const SizedBox(height: 24),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(S.privacyTitle, style: theme.textTheme.titleMedium),
                    const SizedBox(height: 8),
                    Text(S.privacyBody),
                    const SizedBox(height: 8),
                    Text(S.notMedicalAdvice),
                  ],
                ),
              ),
            ),
            CheckboxListTile(
              key: const Key('consent'),
              value: _consent,
              onChanged: _codeSent ? null : (v) => setState(() => _consent = v ?? false),
              title: Text(S.consentCheckbox),
              controlAffinity: ListTileControlAffinity.leading,
              contentPadding: EdgeInsets.zero,
            ),
            const SizedBox(height: 8),
            if (!_codeSent) ...[
              TextField(
                key: const Key('email'),
                controller: _email,
                keyboardType: TextInputType.emailAddress,
                autocorrect: false,
                decoration: InputDecoration(labelText: S.emailLabel, hintText: S.emailHint),
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: 16),
              FilledButton(
                key: const Key('send-code'),
                onPressed: canSend ? _sendCode : null,
                child: Text(S.sendCode),
              ),
            ] else ...[
              Text('${S.codeSentTo} ${_email.text.trim()}'),
              const SizedBox(height: 8),
              TextField(
                key: const Key('code'),
                controller: _code,
                keyboardType: TextInputType.number,
                maxLength: 6,
                decoration: InputDecoration(labelText: S.codeLabel),
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: 8),
              FilledButton(
                key: const Key('sign-in'),
                onPressed: canSignIn ? _signIn : null,
                child: Text(S.signIn),
              ),
              TextButton(
                onPressed: _busy ? null : _sendCode,
                child: Text(S.resendCode),
              ),
              TextButton(
                onPressed: _busy
                    ? null
                    : () => setState(() {
                          _codeSent = false;
                          _code.clear();
                        }),
                child: Text(S.changeEmail),
              ),
            ],
            if (_busy) const LinearProgressIndicator(),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 12),
                child: Text(
                  _error!,
                  key: const Key('error'),
                  style: TextStyle(color: theme.colorScheme.error),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
