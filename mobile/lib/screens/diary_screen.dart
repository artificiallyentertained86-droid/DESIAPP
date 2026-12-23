import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
import '../widgets/queued_meals.dart';
import '../widgets/verdict.dart';
import 'messages.dart';

/// Screen 7: meals by day with verdict dots, a 7-day strip of counts, and removing a meal.
class DiaryScreen extends StatefulWidget {
  const DiaryScreen({super.key});

  @override
  State<DiaryScreen> createState() => _DiaryScreenState();
}

class _DiaryScreenState extends State<DiaryScreen> {
  List<DaySummary>? _week;
  List<Meal>? _meals;
  Object? _error;

  int _seenVersion = -1;

  /// Loads at first and again whenever a meal is saved, removed or queued (it is a tab now).
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final version = AppScope.stateOf(context).mealsVersion;
    if (version != _seenVersion) {
      _seenVersion = version;
      _load();
    }
  }

  Future<void> _load() async {
    final api = AppScope.read(context).notifier!.api;
    try {
      final results = await Future.wait([api.week(), api.meals()]);
      if (!mounted) return;
      setState(() {
        _week = results[0] as List<DaySummary>;
        _meals = results[1] as List<Meal>;
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  Future<void> _delete(Meal meal) async {
    final state = AppScope.read(context).notifier!;
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        content: Text(S.deleteMealQuestion),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(S.cancel)),
          FilledButton(
            key: const Key('confirm-delete'),
            onPressed: () => Navigator.pop(context, true),
            child: Text(S.delete),
          ),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      await state.api.deleteMeal(meal.id!);
      state.mealsChanged(); // reloads this screen and home
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final meals = _meals;
    final byDay = <String, List<Meal>>{};
    for (final meal in meals ?? const <Meal>[]) {
      byDay.putIfAbsent(meal.loggedOn, () => []).add(meal);
    }

    return Scaffold(
      appBar: AppBar(title: Text(S.diaryTitle)),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            // Meals saved on the phone, not sent yet, stay visible even offline (D6.10).
            const QueuedMeals(),
            if (_error != null) ...[
              Text(errorText(_error!)),
              TextButton(onPressed: _load, child: Text(S.tryAgain)),
            ],
            if (_week == null && _error == null) const Center(child: CircularProgressIndicator()),
            if (_week != null) ...[
              Text(S.thisWeek, style: theme.textTheme.titleMedium),
              const SizedBox(height: 8),
              _WeekStrip(days: _week!),
              const SizedBox(height: 16),
            ],
            if (meals != null && meals.isEmpty) Text(S.noMealsThisWeek),
            for (final entry in byDay.entries) ...[
              Padding(
                padding: const EdgeInsets.only(top: 12, bottom: 4),
                child: Text(_dayLabel(context, entry.key), style: theme.textTheme.titleSmall),
              ),
              for (final meal in entry.value)
                ListTile(
                  key: Key('meal-${meal.id}'),
                  leading: VerdictDot(code: meal.verdict.code, label: meal.verdict.label),
                  title: Text(S.mealType(meal.mealType)),
                  subtitle: Text(
                    '${meal.items.map((i) => i.name).join(', ')}\n'
                    '${meal.kcal} kcal · ${gramsText(meal.carbs)} g ${S.carbs.toLowerCase()}',
                  ),
                  isThreeLine: true,
                  trailing: IconButton(
                    key: Key('delete-${meal.id}'),
                    tooltip: S.delete,
                    icon: const Icon(Icons.delete_outline),
                    onPressed: () => _delete(meal),
                  ),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

/// "Thu, 18 Dec 2026" in the app's language (Flutter's own date words).
String _dayLabel(BuildContext context, String isoDate) =>
    MaterialLocalizations.of(context).formatMediumDate(DateTime.parse(isoDate));

/// One-letter weekday in the app's language; DateTime.weekday is 1 (Mon) to 7 (Sun),
/// narrowWeekdays starts on Sunday.
String _weekdayLetter(BuildContext context, String isoDate) =>
    MaterialLocalizations.of(context).narrowWeekdays[DateTime.parse(isoDate).weekday % 7];

/// Seven columns, oldest first: weekday, then green, yellow and red counts.
class _WeekStrip extends StatelessWidget {
  const _WeekStrip({required this.days});

  final List<DaySummary> days;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        for (final day in days)
          Expanded(
            child: Column(
              key: Key('week-${day.date}'),
              children: [
                Text(_weekdayLetter(context, day.date)),
                const SizedBox(height: 4),
                for (final (code, count) in [
                  ('green', day.green),
                  ('yellow', day.yellow),
                  ('red', day.red),
                ])
                  Container(
                    margin: const EdgeInsets.only(bottom: 2),
                    width: 28,
                    height: 22,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: count == 0 ? Colors.transparent : verdictColor(code),
                      borderRadius: BorderRadius.circular(6),
                    ),
                    child: Text(
                      count == 0 ? '·' : '$count',
                      style: TextStyle(color: count == 0 ? null : verdictTextColor(code)),
                    ),
                  ),
              ],
            ),
          ),
      ],
    );
  }
}
