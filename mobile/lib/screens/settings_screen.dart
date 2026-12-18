import 'package:flutter/material.dart';

import '../app.dart';
import '../strings.dart';
import 'messages.dart';

/// Language, Ramadan mode, the full disclaimer and sign out (DECISIONS D6.13).
class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key, required this.onEditProfile});

  final VoidCallback onEditProfile;

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  bool _busy = false;

  Future<void> _run(Future<void> Function() action) async {
    setState(() => _busy = true);
    try {
      await action();
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _signOut() async {
    final state = AppScope.read(context).notifier!;
    final waiting = state.queue.items.length;
    if (waiting > 0) {
      final yes = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          content: Text(S.fill(S.signOutQueued, {'n': waiting})),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: Text(S.cancel)),
            FilledButton(
              key: const Key('confirm-sign-out'),
              onPressed: () => Navigator.pop(context, true),
              child: Text(S.signOut),
            ),
          ],
        ),
      );
      if (yes != true) return;
    }
    if (!mounted) return;
    final navigator = Navigator.of(context);
    await state.signOut();
    navigator.popUntil((route) => route.isFirst);
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    final me = state.me;
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(S.settingsTitle)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_busy) const LinearProgressIndicator(),
          Text(S.chooseLanguage, style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          SegmentedButton<String>(
            key: const Key('settings-language'),
            segments: [
              ButtonSegment(value: 'en', label: Text(S.languageEnglish)),
              ButtonSegment(value: 'ur', label: Text(S.languageUrdu)),
              ButtonSegment(value: 'ur_roman', label: Text(S.languageRoman)),
            ],
            selected: {state.language},
            // The app restarts from home in the new language (D6.5).
            onSelectionChanged: _busy || state.offline
                ? null
                : (value) => _run(() => state.saveLanguage(value.first)),
          ),
          const Divider(height: 32),
          SwitchListTile(
            key: const Key('ramadan-switch'),
            contentPadding: EdgeInsets.zero,
            secondary: const Icon(Icons.nightlight_round),
            title: Text(S.ramadanMode),
            subtitle: Text(S.ramadanModeHelp),
            value: me?.settings.ramadanMode ?? false,
            onChanged: _busy || state.offline || me == null
                ? null
                : (on) => _run(() => state.setRamadanMode(on)),
          ),
          if (me?.settings.ramadanMode ?? false)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(S.ramadanNote, style: theme.textTheme.bodySmall),
            ),
          const Divider(height: 32),
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.person_outline),
            title: Text(S.profileTitle),
            trailing: const Icon(Icons.chevron_right),
            onTap: widget.onEditProfile,
          ),
          ExpansionTile(
            key: const Key('disclaimer'),
            tilePadding: EdgeInsets.zero,
            leading: const Icon(Icons.info_outline),
            title: Text(S.disclaimerTitle),
            childrenPadding: const EdgeInsets.only(bottom: 12),
            children: [
              Text(S.disclaimerBody),
              const SizedBox(height: 12),
              Text(S.privacyBody),
            ],
          ),
          Card(
            color: theme.colorScheme.errorContainer,
            child: ListTile(
              leading: const Icon(Icons.health_and_safety),
              title: Text(S.lowSugarHelp),
            ),
          ),
          const SizedBox(height: 24),
          OutlinedButton.icon(
            key: const Key('sign-out'),
            icon: const Icon(Icons.logout),
            label: Text(S.signOut),
            onPressed: _busy ? null : _signOut,
          ),
        ],
      ),
    );
  }
}
