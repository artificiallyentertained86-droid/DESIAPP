import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../app_state.dart';
import '../strings.dart';
import '../widgets/queued_meals.dart';
import '../widgets/verdict.dart';
import 'camera_screen.dart';
import 'confirm_screen.dart';
import 'diary_screen.dart';
import 'messages.dart';
import 'profile_setup_screen.dart';
import 'settings_screen.dart';

/// Screen 3: today's calories ring, carb and sugar bars, today's meals, and "Scan meal".
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  AppState? _state;
  int _seenVersion = -1;
  DaySummary? _day;
  Object? _error;
  bool _ramadanOffered = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final state = AppScope.stateOf(context);
    if (!identical(state, _state)) {
      _state = state;
    }
    if (state.mealsVersion != _seenVersion) {
      _seenVersion = state.mealsVersion;
      _load();
    }
    if (!_ramadanOffered && (state.me?.settings.ramadanPromptDue ?? false) && !state.offline) {
      _ramadanOffered = true;
      WidgetsBinding.instance.addPostFrameCallback((_) => _offerRamadan());
    }
  }

  /// Once a year, when Ramadan starts: offer Ramadan mode (D6.6).
  Future<void> _offerRamadan() async {
    if (!mounted) return;
    final state = _state!;
    final yes = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (context) => AlertDialog(
        key: const Key('ramadan-offer'),
        title: Text(S.ramadanOfferTitle),
        content: Text(S.ramadanOfferBody),
        actions: [
          TextButton(
            key: const Key('ramadan-not-now'),
            onPressed: () => Navigator.pop(context, false),
            child: Text(S.notNow),
          ),
          FilledButton(
            key: const Key('ramadan-turn-on'),
            onPressed: () => Navigator.pop(context, true),
            child: Text(S.turnOn),
          ),
        ],
      ),
    );
    try {
      if (yes == true) {
        await state.setRamadanMode(true);
      } else {
        await state.dismissRamadanOffer();
      }
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _load() async {
    try {
      final day = await _state!.api.today();
      if (!mounted) return;
      setState(() {
        _day = day;
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  void _open(Widget screen) {
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => screen));
  }

  void _editProfile() {
    final state = _state!;
    _open(ProfileSetupScreen(
      initial: state.me?.profile,
      onDone: (me) {
        state.setMe(me);
        Navigator.of(context).pop();
      },
    ));
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    final me = state.me!;
    return Scaffold(
      appBar: AppBar(
        title: Text(S.appName),
        actions: [
          IconButton(
            key: const Key('open-diary'),
            tooltip: S.diary,
            icon: const Icon(Icons.calendar_month),
            onPressed: () => _open(const DiaryScreen()),
          ),
          PopupMenuButton<String>(
            key: const Key('menu'),
            onSelected: (value) {
              if (value == 'profile') {
                _editProfile();
              } else {
                _open(SettingsScreen(onEditProfile: _editProfile));
              }
            },
            itemBuilder: (_) => [
              PopupMenuItem(value: 'profile', child: Text(S.profileTitle)),
              PopupMenuItem(
                key: const Key('open-settings'),
                value: 'settings',
                child: Text(S.settingsTitle),
              ),
            ],
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (state.offline)
              _Notice(
                key: const Key('offline-banner'),
                icon: Icons.cloud_off,
                text: S.offlineBanner,
              ),
            if (state.readyNotice && state.queue.ready.isNotEmpty)
              _Notice(
                key: const Key('ready-notice'),
                icon: Icons.fact_check,
                text: S.readyNotice,
                action: TextButton(
                  key: const Key('open-ready'),
                  onPressed: () => openQueued(context, state.queue.ready.first),
                  child: Text(S.open),
                ),
              ),
            if (me.settings.ramadanMode)
              _Notice(
                key: const Key('ramadan-note'),
                icon: Icons.nightlight_round,
                text: S.ramadanNote,
              ),
            if (!me.eligible)
              Card(
                key: const Key('not-eligible'),
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(me.eligibilityMessage ?? ''),
                ),
              ),
            if (_error != null && _day == null && !state.offline)
              Column(
                children: [
                  Text(errorText(_error!)),
                  TextButton(onPressed: _load, child: Text(S.tryAgain)),
                ],
              ),
            if (_day == null && _error == null && !state.offline)
              const Padding(
                padding: EdgeInsets.all(32),
                child: Center(child: CircularProgressIndicator()),
              ),
            if (_day != null) ...[
              if (_day!.kcalTarget != null) _Ring(day: _day!),
              if (_day!.carbsTarget != null)
                _Bar(label: S.carbs, used: _day!.carbs, target: _day!.carbsTarget!, unit: 'g'),
              if (_day!.sugarTarget != null)
                _Bar(label: S.sugar, used: _day!.sugar, target: _day!.sugarTarget!, unit: 'g'),
              const SizedBox(height: 16),
              Text(S.todaysMeals, style: Theme.of(context).textTheme.titleMedium),
              if (_day!.meals.isEmpty)
                Padding(padding: EdgeInsets.all(8), child: Text(S.noMealsYet)),
              for (final meal in _day!.meals)
                ListTile(
                  leading: VerdictDot(code: meal.verdict.code, label: meal.verdict.label),
                  title: Text(S.mealType(meal.mealType)),
                  subtitle: Text(
                    '${meal.items.map((i) => i.name).join(', ')}\n'
                    '${meal.kcal} kcal · ${gramsText(meal.carbs)} g ${S.carbs.toLowerCase()}',
                  ),
                  isThreeLine: true,
                ),
            ],
            const QueuedMeals(),
            const SizedBox(height: 96),
          ],
        ),
      ),
      floatingActionButtonLocation: FloatingActionButtonLocation.centerFloat,
      floatingActionButton: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          SizedBox(
            width: 260,
            height: 64,
            child: FilledButton.icon(
              key: const Key('scan-meal'),
              icon: const Icon(Icons.photo_camera, size: 28),
              label: Text(S.scanMeal, style: TextStyle(fontSize: 20)),
              onPressed: () => _open(const CameraScreen()),
            ),
          ),
          TextButton(
            key: const Key('add-manual'),
            onPressed: () => _open(ConfirmScreen(
              mealType: mealTypeFor(DateTime.now(), ramadan: me.settings.ramadanMode),
              scan: null,
            )),
            child: Text(S.addWithoutPhoto),
          ),
        ],
      ),
    );
  }
}

/// A coloured card with an icon and text, and an optional button.
class _Notice extends StatelessWidget {
  const _Notice({super.key, required this.icon, required this.text, this.action});

  final IconData icon;
  final String text;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Card(
      color: Theme.of(context).colorScheme.secondaryContainer,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            Icon(icon),
            const SizedBox(width: 12),
            Expanded(child: Text(text)),
            if (action != null) action!,
          ],
        ),
      ),
    );
  }
}

class _Ring extends StatelessWidget {
  const _Ring({required this.day});

  final DaySummary day;

  @override
  Widget build(BuildContext context) {
    final target = day.kcalTarget!;
    final left = target - day.kcal;
    final theme = Theme.of(context);
    return Center(
      child: SizedBox(
        width: 200,
        height: 200,
        child: Stack(
          alignment: Alignment.center,
          children: [
            SizedBox.expand(
              child: CircularProgressIndicator(
                value: (day.kcal / target).clamp(0.0, 1.0),
                strokeWidth: 14,
                backgroundColor: theme.colorScheme.surfaceContainerHighest,
              ),
            ),
            Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('${left.abs()}', key: const Key('kcal-left'), style: theme.textTheme.displaySmall),
                Text(left >= 0 ? S.kcalLeft : S.kcalOver),
                Text('${day.kcal} / $target kcal', style: theme.textTheme.bodySmall),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _Bar extends StatelessWidget {
  const _Bar({required this.label, required this.used, required this.target, required this.unit});

  final String label;
  final int used;
  final int target;
  final String unit;

  @override
  Widget build(BuildContext context) {
    final over = used > target;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('$label: $used / $target $unit'),
          const SizedBox(height: 4),
          LinearProgressIndicator(
            value: (used / target).clamp(0.0, 1.0),
            minHeight: 12,
            borderRadius: BorderRadius.circular(6),
            color: over ? verdictColor('red') : null,
          ),
        ],
      ),
    );
  }
}
