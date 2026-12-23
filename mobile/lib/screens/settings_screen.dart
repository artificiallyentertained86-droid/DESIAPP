import 'package:flutter/material.dart';

import '../app.dart';
import '../share_file.dart';
import '../strings.dart';
import 'messages.dart';
import 'my_foods_screen.dart';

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

  Future<void> _download() => _run(() async {
        final state = AppScope.read(context).notifier!;
        final text = await state.exportData();
        await shareText('desiplate-my-data.json', text);
      });

  Future<void> _deleteAccount() async {
    final state = AppScope.read(context).notifier!;
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(S.deleteAccountQuestion),
        content: Text(S.deleteAccountBody),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(S.cancel)),
          FilledButton(
            key: const Key('confirm-delete-account'),
            style: FilledButton.styleFrom(backgroundColor: Theme.of(context).colorScheme.error),
            onPressed: () => Navigator.pop(context, true),
            child: Text(S.deleteAccount),
          ),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    try {
      await state.deleteAccount();
      messenger.showSnackBar(SnackBar(content: Text(S.accountDeleted)));
      navigator.popUntil((route) => route.isFirst);
    } catch (e) {
      if (mounted) {
        setState(() => _busy = false);
        showError(context, e);
      }
    }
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
          ListTile(
            key: const Key('open-my-foods'),
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.restaurant_menu),
            title: Text(S.myFoods),
            subtitle: Text(S.myFoodsHelp),
            trailing: const Icon(Icons.chevron_right),
            enabled: !state.offline,
            onTap: () => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => const MyFoodsScreen())),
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
          const Divider(height: 32),
          ListTile(
            key: const Key('download-data'),
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.download),
            title: Text(S.downloadMyData),
            subtitle: Text(S.downloadMyDataHelp),
            enabled: !_busy && !state.offline,
            onTap: _download,
          ),
          const SizedBox(height: 16),
          OutlinedButton.icon(
            key: const Key('sign-out'),
            icon: const Icon(Icons.logout),
            label: Text(S.signOut),
            onPressed: _busy ? null : _signOut,
          ),
          const SizedBox(height: 8),
          TextButton.icon(
            key: const Key('delete-account'),
            style: TextButton.styleFrom(foregroundColor: theme.colorScheme.error),
            icon: const Icon(Icons.delete_forever),
            label: Text(S.deleteAccount),
            onPressed: _busy || state.offline ? null : _deleteAccount,
          ),
        ],
      ),
    );
  }
}
