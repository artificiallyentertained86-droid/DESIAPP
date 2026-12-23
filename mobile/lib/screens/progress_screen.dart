import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../budget.dart';
import '../strings.dart';
import '../theme.dart';
import '../widgets/charts.dart';
import 'messages.dart';

/// Progress (M9): this week (Monday to Sunday) or the last four weeks. Carbs per day against
/// the daily target, the mix of green, yellow and red meals, daily averages, where the carbs
/// came from, and the meal to watch. Worked out on the phone from the diary (GET /meals).
class ProgressScreen extends StatefulWidget {
  const ProgressScreen({super.key});

  @override
  State<ProgressScreen> createState() => _ProgressScreenState();
}

class _ProgressScreenState extends State<ProgressScreen> {
  bool _month = false;
  List<Meal>? _meals;
  Object? _error;
  int _seenVersion = -1;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final version = AppScope.stateOf(context).mealsVersion;
    if (version != _seenVersion) {
      _seenVersion = version;
      _load();
    }
  }

  /// The days shown, oldest first, as YYYY-MM-DD.
  List<String> get _days {
    final today = DateTime.now();
    final day = DateTime(today.year, today.month, today.day);
    if (_month) return [for (var n = 27; n >= 0; n--) isoDate(day.subtract(Duration(days: n)))];
    final monday = day.subtract(Duration(days: day.weekday - 1));
    return [for (var n = 0; n < 7; n++) isoDate(monday.add(Duration(days: n)))];
  }

  Future<void> _load() async {
    final api = AppScope.read(context).notifier!.api;
    final days = _days;
    final today = isoDate(DateTime.now());
    try {
      final meals = await api.meals(from: days.first, to: today);
      if (mounted) {
        setState(() {
          _meals = meals;
          _error = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  void _setRange(bool month) {
    if (month == _month) return;
    setState(() {
      _month = month;
      _meals = null;
    });
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    final targets = state.me?.targets;
    final meals = _meals;
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
            children: [
              Row(
                children: [
                  Expanded(child: Text(S.progressTitle, style: Theme.of(context).textTheme.headlineSmall)),
                  _RangeSwitch(month: _month, onChanged: _setRange),
                ],
              ),
              const SizedBox(height: 16),
              if (_error != null) ...[
                Text(errorText(_error!)),
                TextButton(onPressed: _load, child: Text(S.tryAgain)),
              ],
              if (meals == null && _error == null)
                const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
              if (meals != null && meals.isEmpty)
                Panel(key: const Key('progress-empty'), child: Text(S.progressEmpty)),
              if (meals != null && meals.isNotEmpty)
                ..._content(context, _Stats.of(meals, _days), targets),
            ],
          ),
        ),
      ),
    );
  }

  List<Widget> _content(BuildContext context, _Stats stats, Targets? targets) {
    final weekdays = MaterialLocalizations.of(context).narrowWeekdays;
    final today = isoDate(DateTime.now());
    return [
      if (targets != null) ...[
        Container(
          key: const Key('progress-summary'),
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(color: Palette.green, borderRadius: BorderRadius.circular(24)),
          child: Row(
            children: [
              Container(
                width: 60,
                height: 60,
                decoration: const BoxDecoration(color: Palette.gold, shape: BoxShape.circle),
                child: const Icon(Icons.emoji_events_outlined, color: Palette.green, size: 30),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      S.fill(S.daysOnTarget, {'n': stats.daysOnTarget(targets.carbsDay), 'm': stats.daysWithMeals}),
                      style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      S.fill(S.streak, {'n': stats.streak(targets.carbsDay, today)}),
                      style: const TextStyle(color: Color(0xE6FFFFFF), fontSize: 14, height: 1.4),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        Panel(
          key: const Key('carbs-chart'),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(child: Text(S.carbsEachDay, style: Theme.of(context).textTheme.titleMedium)),
                  Text(S.fill(S.targetGrams, {'n': targets.carbsDay}),
                      style: const TextStyle(fontSize: 13, color: Palette.muted)),
                ],
              ),
              const SizedBox(height: 12),
              DayBars(
                height: 140,
                target: targets.carbsDay.toDouble(),
                semanticLabel: S.carbsEachDay,
                bars: [
                  for (final day in stats.days)
                    DayBar(
                      label: _month ? '' : weekdays[DateTime.parse(day).weekday % 7],
                      value: stats.carbs[day] ?? 0.0,
                      valueText: _month || (stats.carbs[day] ?? 0) == 0 ? null : '${(stats.carbs[day] ?? 0).round()}',
                      kind: day == today
                          ? BarKind.today
                          : day.compareTo(today) > 0 || (stats.meals[day] ?? 0) == 0
                              ? BarKind.empty
                              : (stats.carbs[day] ?? 0) > targets.carbsDay
                                  ? BarKind.over
                                  : BarKind.onTarget,
                    ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
      ],
      _VerdictMix(green: stats.green, yellow: stats.yellow, red: stats.red),
      const SizedBox(height: 14),
      Row(
        children: [
          Expanded(child: _Average(label: S.carbs, value: '${stats.average(stats.carbs)}', unit: S.gramsADay)),
          const SizedBox(width: 10),
          Expanded(child: _Average(label: S.calories, value: '${stats.average(stats.kcal)}', unit: S.kcalADay)),
          const SizedBox(width: 10),
          Expanded(child: _Average(label: S.sugar, value: '${stats.average(stats.sugar)}', unit: S.gramsADay)),
        ],
      ),
      const SizedBox(height: 14),
      if (stats.carbsByCategory.isNotEmpty) ...[
        Panel(
          key: const Key('carb-sources'),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(S.carbSources, style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 12),
              for (final (category, share) in stats.topCategories(3)) ...[
                Row(
                  children: [
                    Expanded(child: Text(S.category(category), style: const TextStyle(fontWeight: FontWeight.w600))),
                    Text('$share%', style: const TextStyle(color: Palette.muted)),
                  ],
                ),
                const SizedBox(height: 6),
                ThinBar(value: share / 100, color: Palette.green, track: Palette.greenSoft, height: 8),
                const SizedBox(height: 12),
              ],
            ],
          ),
        ),
        const SizedBox(height: 14),
      ],
      if (stats.toWatch != null) _ToWatch(meal: stats.toWatch!),
    ];
  }
}

class _RangeSwitch extends StatelessWidget {
  const _RangeSwitch({required this.month, required this.onChanged});

  final bool month;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    Widget option(String key, String label, bool selected, bool value) => Semantics(
          selected: selected,
          button: true,
          child: Material(
            color: selected ? Colors.white : Colors.transparent,
            borderRadius: BorderRadius.circular(18),
            child: InkWell(
              key: Key('range-$key'),
              borderRadius: BorderRadius.circular(18),
              onTap: () => onChanged(value),
              child: Container(
                constraints: const BoxConstraints(minHeight: 44, minWidth: 72),
                alignment: Alignment.center,
                padding: const EdgeInsets.symmetric(horizontal: 12),
                child: Text(label,
                    style: TextStyle(
                        fontWeight: FontWeight.w700, color: selected ? Palette.green : Palette.muted)),
              ),
            ),
          ),
        );
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(color: const Color(0xFFE9E4D8), borderRadius: BorderRadius.circular(22)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          option('week', S.rangeWeek, !month, false),
          option('month', S.rangeMonth, month, true),
        ],
      ),
    );
  }
}

class _VerdictMix extends StatelessWidget {
  const _VerdictMix({required this.green, required this.yellow, required this.red});

  final int green, yellow, red;

  @override
  Widget build(BuildContext context) {
    Widget count(int n, String word, Color color) => Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('$n', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: color)),
            Text(word, style: const TextStyle(fontSize: 13, color: Palette.muted)),
          ],
        );
    final total = green + yellow + red;
    return Panel(
      key: const Key('verdict-mix'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(S.mealsInRange, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 12),
          if (total > 0)
            ClipRRect(
              borderRadius: BorderRadius.circular(7),
              child: SizedBox(
                height: 14,
                child: Row(
                  children: [
                    if (green > 0) Expanded(flex: green, child: const ColoredBox(color: Palette.okBar)),
                    if (yellow > 0) Expanded(flex: yellow, child: const ColoredBox(color: Palette.warnBar)),
                    if (red > 0) Expanded(flex: red, child: const ColoredBox(color: Palette.badBar)),
                  ],
                ),
              ),
            ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(child: count(green, S.wordGreen, const Color(0xFF1E6B3E))),
              Expanded(child: count(yellow, S.wordYellow, const Color(0xFF7A4E00))),
              Expanded(child: count(red, S.wordRed, Palette.badBar)),
            ],
          ),
        ],
      ),
    );
  }
}

class _Average extends StatelessWidget {
  const _Average({required this.label, required this.value, required this.unit});

  final String label, value, unit;

  @override
  Widget build(BuildContext context) {
    return Panel(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Palette.muted)),
          FittedBox(child: Text(value, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800))),
          Text(unit, style: const TextStyle(fontSize: 12, color: Palette.muted)),
        ],
      ),
    );
  }
}

class _ToWatch extends StatelessWidget {
  const _ToWatch({required this.meal});

  final Meal meal;

  @override
  Widget build(BuildContext context) {
    final date = MaterialLocalizations.of(context).formatMediumDate(DateTime.parse(meal.loggedOn));
    return Panel(
      key: const Key('meal-to-watch'),
      color: Palette.amberSoft,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('${S.mealToWatch} · ${S.mealType(meal.mealType)}, $date',
              style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Palette.amberInk)),
          const SizedBox(height: 6),
          Text('${meal.items.map((i) => i.name).join(', ')}: ${meal.verdict.label}',
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
          if (meal.verdict.swap != null) ...[
            const SizedBox(height: 6),
            Text(meal.verdict.swap!, style: const TextStyle(fontSize: 14, height: 1.45, color: Palette.amberInk)),
          ],
        ],
      ),
    );
  }
}

/// Totals per day and over the range, from the meals in the diary.
class _Stats {
  _Stats(this.days);

  factory _Stats.of(List<Meal> meals, List<String> days) {
    final s = _Stats(days);
    final inRange = days.toSet();
    for (final meal in meals) {
      final day = meal.loggedOn;
      if (!inRange.contains(day)) continue;
      s.kcal[day] = (s.kcal[day] ?? 0.0) + meal.kcal;
      s.carbs[day] = (s.carbs[day] ?? 0.0) + meal.carbs;
      s.sugar[day] = (s.sugar[day] ?? 0.0) + meal.sugar;
      s.meals[day] = (s.meals[day] ?? 0) + 1;
      switch (meal.verdict.code) {
        case 'green':
          s.green++;
        case 'yellow':
          s.yellow++;
        case 'red':
          s.red++;
      }
      for (final item in meal.items) {
        if (item.category.isEmpty) continue;
        s.carbsByCategory[item.category] = (s.carbsByCategory[item.category] ?? 0.0) + item.carbs;
      }
      // The newest red meal, or else the newest yellow one (meals come newest first).
      final current = s.toWatch;
      if (meal.verdict.code == 'red' && (current == null || current.verdict.code != 'red')) {
        s.toWatch = meal;
      } else if (meal.verdict.code == 'yellow' && current == null) {
        s.toWatch = meal;
      }
    }
    return s;
  }

  final List<String> days;
  final Map<String, double> kcal = {}, carbs = {}, sugar = {};
  final Map<String, int> meals = {};
  final Map<String, double> carbsByCategory = {};
  int green = 0, yellow = 0, red = 0;
  Meal? toWatch;

  int get daysWithMeals => meals.length;

  int daysOnTarget(int carbsTarget) =>
      meals.keys.where((day) => (carbs[day] ?? 0) <= carbsTarget).length;

  /// Days in a row, counting back from the latest day with meals, within the carb target.
  /// Today counts only once it is within the target so far.
  int streak(int carbsTarget, String today) {
    var n = 0;
    for (final day in days.reversed) {
      if (day.compareTo(today) > 0) continue;
      final count = meals[day] ?? 0;
      if (count == 0) {
        if (day == today) continue; // nothing logged yet today: look at yesterday
        break;
      }
      if ((carbs[day] ?? 0) > carbsTarget) break;
      n++;
    }
    return n;
  }

  int average(Map<String, double> values) =>
      meals.isEmpty ? 0 : (values.values.fold<double>(0, (a, b) => a + b) / meals.length).round();

  List<(String, int)> topCategories(int count) {
    final total = carbsByCategory.values.fold<double>(0, (a, b) => a + b);
    if (total <= 0) return const [];
    final sorted = carbsByCategory.entries.toList()..sort((a, b) => b.value.compareTo(a.value));
    return [for (final e in sorted.take(count)) (e.key, (e.value / total * 100).round())];
  }
}
