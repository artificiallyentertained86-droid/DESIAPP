import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../app_state.dart';
import '../budget.dart';
import '../strings.dart';
import '../theme.dart';
import '../widgets/charts.dart';
import '../widgets/queued_meals.dart';
import '../widgets/verdict.dart';
import 'camera_screen.dart';
import 'confirm_screen.dart';
import 'messages.dart';
import 'profile_setup_screen.dart';
import 'settings_screen.dart';

/// Screen 3, redesigned (M9): the Daily / Weekly switch, calories left on a ring, carbs and
/// sugar, the next meal's budget, "Scan my meal", today's meals, the week's bars and a tip.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, this.onOpenProgress});

  /// Opens the Progress tab (from "See progress").
  final VoidCallback? onOpenProgress;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  AppState? _state;
  int _seenVersion = -1;
  String? _seenPeriod;
  DaySummary? _day;
  List<DaySummary>? _week;
  Object? _error;
  bool _ramadanOffered = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final state = AppScope.stateOf(context);
    _state = state;
    if (state.mealsVersion != _seenVersion || state.caloriePeriod != _seenPeriod) {
      _seenVersion = state.mealsVersion;
      _seenPeriod = state.caloriePeriod;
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
    final api = _state!.api;
    final weekly = _state!.caloriePeriod == 'week';
    try {
      final day = await api.today();
      if (!mounted) return;
      setState(() {
        _day = day;
        _error = null;
      });
      // The week's bars come second: home works without them.
      final week = await api.week(endDate: weekly ? sundayOf(day.date) : null);
      if (mounted) setState(() => _week = week);
    } catch (e) {
      if (mounted) setState(() => _error = _day == null ? e : null);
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

  Future<void> _setPeriod(String value) async {
    try {
      await _state!.setCaloriePeriod(value);
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  List<Widget> _targetCards(Me me, DaySummary day, WeekPlan? plan, bool weekly) => [
        _PeriodSwitch(weekly: weekly, onChanged: _setPeriod),
        const SizedBox(height: 12),
        _Hero(day: day, plan: plan, weekly: weekly),
        const SizedBox(height: 14),
        _NextMeal(me: me, day: day, plan: plan),
        const SizedBox(height: 14),
      ];

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    final me = state.me!;
    final day = _day;
    final weekly = state.caloriePeriod == 'week';
    final hasTargets = day?.kcalTarget != null && me.eligible;
    final loadedWeek = _week;
    final week = loadedWeek != null && loadedWeek.length == 7 ? loadedWeek : null;
    final weekDay = week != null ? day : null;
    final plan = weekDay != null && week != null && hasTargets && weekly
        ? WeekPlan.from(dailyTarget: weekDay.kcalTarget!, week: week, today: weekDay.date)
        : null;

    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
            children: [
              _Header(onEditProfile: _editProfile, onSettings: () => _open(SettingsScreen(onEditProfile: _editProfile))),
              const SizedBox(height: 12),
              if (state.offline)
                _Notice(key: const Key('offline-banner'), icon: Icons.cloud_off, text: S.offlineBanner),
              if (state.readyNotice && state.queue.ready.isNotEmpty)
                _Notice(
                  key: const Key('ready-notice'),
                  icon: Icons.fact_check_outlined,
                  text: S.readyNotice,
                  action: TextButton(
                    key: const Key('open-ready'),
                    onPressed: () => openQueued(context, state.queue.ready.first),
                    child: Text(S.open),
                  ),
                ),
              if (me.settings.ramadanMode)
                _Notice(key: const Key('ramadan-note'), icon: Icons.nightlight_round, text: S.ramadanNote),
              if (!me.eligible)
                Padding(
                  padding: const EdgeInsets.only(bottom: 14),
                  child: Panel(key: const Key('not-eligible'), child: Text(me.eligibilityMessage ?? '')),
                ),
              if (_error != null && day == null && !state.offline)
                Column(children: [
                  Text(errorText(_error!)),
                  TextButton(onPressed: _load, child: Text(S.tryAgain)),
                ]),
              if (day == null && _error == null && !state.offline)
                const Padding(
                  padding: EdgeInsets.all(32),
                  child: Center(child: CircularProgressIndicator()),
                ),
              if (hasTargets) ..._targetCards(me, day!, plan, weekly),
              _ScanButtons(
                onScan: () => _open(const CameraScreen()),
                onManual: () => _open(ConfirmScreen(
                  mealType: mealTypeFor(DateTime.now(), ramadan: me.settings.ramadanMode),
                  scan: null,
                )),
              ),
              if (day != null) ...[
                const SizedBox(height: 18),
                _TodaysMeals(day: day),
              ],
              const QueuedMeals(),
              if (hasTargets && weekDay != null && week != null) ...[
                const SizedBox(height: 14),
                _WeekCard(
                  day: weekDay,
                  week: week,
                  plan: plan,
                  onOpenProgress: widget.onOpenProgress,
                ),
              ],
              const SizedBox(height: 14),
              const _Tip(),
            ],
          ),
        ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.onEditProfile, required this.onSettings});

  final VoidCallback onEditProfile;
  final VoidCallback onSettings;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(S.appName, style: theme.textTheme.bodySmall?.copyWith(color: Palette.muted)),
              Text(S.greeting, style: theme.textTheme.headlineSmall),
            ],
          ),
        ),
        PopupMenuButton<String>(
          key: const Key('menu'),
          tooltip: S.menu,
          icon: const CircleAvatar(
            radius: 22,
            backgroundColor: Colors.white,
            child: Icon(Icons.person_outline, color: Palette.ink),
          ),
          onSelected: (value) => value == 'profile' ? onEditProfile() : onSettings(),
          itemBuilder: (_) => [
            PopupMenuItem(value: 'profile', child: Text(S.profileTitle)),
            PopupMenuItem(key: const Key('open-settings'), value: 'settings', child: Text(S.settingsTitle)),
          ],
        ),
      ],
    );
  }
}

/// "Track calories by: Daily | Weekly" (D9.4).
class _PeriodSwitch extends StatelessWidget {
  const _PeriodSwitch({required this.weekly, required this.onChanged});

  final bool weekly;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) {
    Widget option(String value, String label, bool selected) => Semantics(
          selected: selected,
          button: true,
          child: Material(
            color: selected ? Colors.white : Colors.transparent,
            borderRadius: BorderRadius.circular(18),
            child: InkWell(
              key: Key('period-$value'),
              borderRadius: BorderRadius.circular(18),
              onTap: () => onChanged(value),
              child: Container(
                constraints: const BoxConstraints(minHeight: 44, minWidth: 84),
                alignment: Alignment.center,
                padding: const EdgeInsets.symmetric(horizontal: 14),
                child: Text(
                  label,
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    color: selected ? Palette.green : Palette.muted,
                  ),
                ),
              ),
            ),
          ),
        );
    return Row(
      children: [
        Expanded(
          child: Text(S.trackCaloriesBy,
              style: const TextStyle(fontWeight: FontWeight.w600, color: Palette.muted)),
        ),
        Container(
          padding: const EdgeInsets.all(4),
          decoration: BoxDecoration(
            color: const Color(0xFFE9E4D8),
            borderRadius: BorderRadius.circular(22),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              option('day', S.periodDaily, !weekly),
              option('week', S.periodWeekly, weekly),
            ],
          ),
        ),
      ],
    );
  }
}

/// The green card: the ring with calories left, a line about the day or week, two tiles.
class _Hero extends StatelessWidget {
  const _Hero({required this.day, required this.plan, required this.weekly});

  final DaySummary day;
  final WeekPlan? plan;
  final bool weekly;

  @override
  Widget build(BuildContext context) {
    final kcalTarget = day.kcalTarget!;
    final carbsTarget = day.carbsTarget;
    final sugarTarget = day.sugarTarget;
    final p = plan;

    final int left;
    final double used;
    final String unit, kicker, title, sub;
    final List<(String, String, String, double)> tiles;
    final carbsTile = carbsTarget == null
        ? null
        : (
            S.carbsLeftToday,
            '${carbsTarget - day.carbs} g',
            S.fill(S.ofGrams, {'n': carbsTarget}),
            day.carbs / carbsTarget,
          );
    if (weekly && p != null) {
      left = p.left;
      used = p.eaten / p.target;
      unit = left >= 0 ? S.kcalLeftWeek : S.kcalOverWeek;
      kicker = S.thisWeek;
      title = S.fill(S.weekPerDay, {'kcal': p.perDay, 'n': p.daysLeft});
      sub = S.fill(S.eatenThisWeek, {'eaten': p.eaten, 'target': p.target});
      tiles = [
        (S.todaysShare, '${p.todayLeft}', S.fill(S.kcalLeftOf, {'n': p.perDay}),
            p.perDay == 0 ? 1.0 : p.todayEaten / p.perDay),
        if (carbsTile != null) carbsTile,
      ];
    } else {
      left = kcalTarget - day.kcal;
      used = day.kcal / kcalTarget;
      unit = left >= 0 ? S.kcalLeft : S.kcalOver;
      kicker = S.todayLabel;
      title = left >= 0 && (carbsTarget == null || day.carbs <= carbsTarget) ? S.onTrack : S.overToday;
      sub = S.fill(S.eatenToday, {'eaten': day.kcal, 'target': kcalTarget, 'n': day.mealsCount});
      tiles = [
        if (carbsTile != null) carbsTile,
        if (sugarTarget != null)
          (S.addedSugar, '${day.sugar} g', S.fill(S.ofGrams, {'n': sugarTarget}), day.sugar / sugarTarget),
      ];
    }

    return Container(
      key: const Key('hero'),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(color: Palette.green, borderRadius: BorderRadius.circular(24)),
      child: DefaultTextStyle.merge(
        style: const TextStyle(color: Colors.white),
        child: Column(
          children: [
            Row(
              children: [
                BudgetRing(
                  used: used,
                  semanticLabel: '${left.abs()} $unit',
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      FittedBox(
                        child: Text(
                          '${left.abs()}',
                          key: const Key('kcal-left'),
                          style: const TextStyle(
                              color: Colors.white, fontSize: 28, fontWeight: FontWeight.w800, height: 1),
                        ),
                      ),
                      const SizedBox(height: 4),
                      SizedBox(
                        width: 92,
                        child: Text(unit,
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: Color(0xE6FFFFFF), fontSize: 12, height: 1.25)),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(kicker.toUpperCase(),
                          style: const TextStyle(
                              fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 0.6, color: Color(0xD9FFFFFF))),
                      const SizedBox(height: 6),
                      Text(title, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700, height: 1.25)),
                      const SizedBox(height: 6),
                      Text(sub, style: const TextStyle(fontSize: 14, color: Color(0xE6FFFFFF), height: 1.4)),
                    ],
                  ),
                ),
              ],
            ),
            if (tiles.isNotEmpty) ...[
              const SizedBox(height: 16),
              Row(
                children: [
                  for (final (i, (label, value, of, fraction)) in tiles.indexed) ...[
                    if (i > 0) const SizedBox(width: 10),
                    Expanded(child: _Tile(label: label, value: value, of: of, fraction: fraction)),
                  ],
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile({required this.label, required this.value, required this.of, required this.fraction});

  final String label, value, of;
  final double fraction;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
      decoration: BoxDecoration(color: const Color(0x1AFFFFFF), borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 13, color: Color(0xE6FFFFFF))),
          const SizedBox(height: 4),
          Text.rich(TextSpan(children: [
            TextSpan(text: value, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
            TextSpan(text: '  $of', style: const TextStyle(fontSize: 12, color: Color(0xE6FFFFFF))),
          ])),
          const SizedBox(height: 8),
          ThinBar(value: fraction),
        ],
      ),
    );
  }
}

/// The next meal's share of the day, in grams and in roti (D9.5).
class _NextMeal extends StatelessWidget {
  const _NextMeal({required this.me, required this.day, required this.plan});

  final Me me;
  final DaySummary day;
  final WeekPlan? plan;

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    final type = mealTypeFor(DateTime.now(), ramadan: me.settings.ramadanMode);
    final budget = me.budgetFor(type);
    if (budget == null) return const SizedBox.shrink();
    final carbsLeft = day.carbsTarget == null ? budget.carbs : day.carbsTarget! - day.carbs;
    final kcalLeft = plan != null ? plan!.todayLeft : day.kcalTarget! - day.kcal;
    final carbs = carbsLeft < budget.carbs ? (carbsLeft < 0 ? 0 : carbsLeft) : budget.carbs;
    final kcal = kcalLeft < budget.kcal ? (kcalLeft < 0 ? 0 : kcalLeft) : budget.kcal;
    final roti = state.foodCache.byCode('roti_wheat');
    final rotiCarbs = roti == null ? 0.0 : roti.carbsPer100 * roti.defaultPortion.grams / 100;
    final rotiCount = rotiCarbs <= 0 ? 0.0 : (carbs / rotiCarbs * 2).round() / 2;

    Widget box(String value, String label) => Expanded(
          child: Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: Palette.greenSoft, borderRadius: BorderRadius.circular(14)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(value,
                    style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: Palette.green)),
                Text(label, style: const TextStyle(fontSize: 13, color: Palette.muted)),
              ],
            ),
          ),
        );

    return Panel(
      key: const Key('next-meal'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(S.fill(S.nextMealBudget, {'meal': S.mealType(type)}),
                    style: Theme.of(context).textTheme.titleMedium),
              ),
              Text(S.nextMeal, style: const TextStyle(fontSize: 13, color: Palette.muted)),
            ],
          ),
          const SizedBox(height: 10),
          Row(children: [
            box('$carbs g', S.carbs),
            const SizedBox(width: 10),
            box('$kcal', 'kcal'),
          ]),
          if (carbs < budget.carbs) ...[
            const SizedBox(height: 10),
            Text(S.fill(S.lessLeftToday, {'n': carbs}), style: const TextStyle(fontSize: 14, color: Palette.muted)),
          ],
          if (rotiCount >= 0.5) ...[
            const SizedBox(height: 10),
            Text(S.fill(S.rotiHint, {'n': gramsText(rotiCount)}),
                style: const TextStyle(fontSize: 14, color: Palette.muted, height: 1.4)),
          ],
        ],
      ),
    );
  }
}

class _ScanButtons extends StatelessWidget {
  const _ScanButtons({required this.onScan, required this.onManual});

  final VoidCallback onScan;
  final VoidCallback onManual;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SizedBox(
          height: 64,
          child: FilledButton.icon(
            key: const Key('scan-meal'),
            style: FilledButton.styleFrom(
              backgroundColor: Palette.saffron,
              foregroundColor: Colors.white,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(32)),
            ),
            icon: const Icon(Icons.photo_camera_outlined, size: 28),
            label: Text(S.scanMeal, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
            onPressed: onScan,
          ),
        ),
        const SizedBox(height: 10),
        OutlinedButton(
          key: const Key('add-manual'),
          onPressed: onManual,
          child: Text(S.addWithoutPhoto),
        ),
      ],
    );
  }
}

class _TodaysMeals extends StatelessWidget {
  const _TodaysMeals({required this.day});

  final DaySummary day;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(child: Text(S.todaysMeals, style: theme.textTheme.titleMedium)),
            if (day.mealsCount > 0)
              Text(
                S.fill(S.verdictCounts, {'green': day.green, 'yellow': day.yellow, 'red': day.red}),
                style: const TextStyle(fontSize: 13, color: Palette.muted, fontWeight: FontWeight.w600),
              ),
          ],
        ),
        const SizedBox(height: 8),
        if (day.meals.isEmpty) Padding(padding: const EdgeInsets.all(8), child: Text(S.noMealsYet)),
        for (final (i, meal) in day.meals.indexed)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Panel(
              key: Key('meal-card-$i'),
              padding: const EdgeInsets.all(14),
              child: Row(
                children: [
                  VerdictDot(code: meal.verdict.code, label: meal.verdict.label),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(S.mealType(meal.mealType),
                            style: const TextStyle(fontSize: 13, color: Palette.muted)),
                        Text(meal.items.map((it) => it.name).join(', '),
                            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                        Text('${meal.kcal} kcal · ${gramsText(meal.carbs)} g ${S.carbs.toLowerCase()}',
                            style: const TextStyle(fontSize: 13, color: Palette.muted)),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  VerdictPill(code: meal.verdict.code, label: meal.verdict.label),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

/// Daily: the last seven days against the daily target. Weekly: Monday to Sunday, with
/// dashed bars for what is left for each coming day.
class _WeekCard extends StatelessWidget {
  const _WeekCard({required this.day, required this.week, required this.plan, this.onOpenProgress});

  final DaySummary day;
  final List<DaySummary> week;
  final WeekPlan? plan;
  final VoidCallback? onOpenProgress;

  @override
  Widget build(BuildContext context) {
    final target = day.kcalTarget!;
    // Flutter's own one-letter weekdays, in the app's language (narrowWeekdays starts on Sunday).
    final weekdays = MaterialLocalizations.of(context).narrowWeekdays;
    String letter(String date) => weekdays[DateTime.parse(date).weekday % 7];
    final p = plan;
    final List<DayBar> bars;
    final String title, note;
    final double line;
    if (p != null) {
      line = p.perDay.toDouble();
      bars = [
        for (final d in week)
          d.date.compareTo(day.date) < 0
              ? DayBar(label: letter(d.date), value: d.kcal.toDouble(),
                  kind: d.kcal > target ? BarKind.over : BarKind.onTarget)
              : d.date == day.date
                  ? DayBar(label: letter(d.date), value: d.kcal.toDouble(), kind: BarKind.today)
                  : DayBar(label: letter(d.date), value: p.perDay.toDouble(), kind: BarKind.planned),
      ];
      title = S.thisWeek;
      note = S.weekChartNote;
    } else {
      line = target.toDouble();
      final past = week.where((d) => d.date != day.date && d.mealsCount > 0).toList();
      final under = past.where((d) => d.kcal <= target).length;
      bars = [
        for (final d in week)
          DayBar(
            label: letter(d.date),
            value: d.kcal.toDouble(),
            kind: d.date == day.date
                ? BarKind.today
                : d.mealsCount == 0
                    ? BarKind.empty
                    : d.kcal > target
                        ? BarKind.over
                        : BarKind.onTarget,
          ),
      ];
      title = S.last7Days;
      note = S.fill(S.dayChartNote, {'kcal': target, 'n': under, 'm': past.length});
    }
    return Panel(
      key: const Key('week-card'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
              if (onOpenProgress != null)
                TextButton(key: const Key('see-progress'), onPressed: onOpenProgress, child: Text(S.seeProgress)),
            ],
          ),
          const SizedBox(height: 8),
          DayBars(bars: bars, target: line, semanticLabel: note),
          const SizedBox(height: 10),
          Text(note, style: const TextStyle(fontSize: 14, color: Palette.muted, height: 1.4)),
        ],
      ),
    );
  }
}

/// A short tip that changes every day. Draft wording until the clinician approves it (Q23).
class _Tip extends StatelessWidget {
  const _Tip();

  static const count = 6;

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final dayOfYear = now.difference(DateTime(now.year)).inDays;
    return Panel(
      color: Palette.greenSoft,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.lightbulb_outline, color: Palette.green),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(S.tipTitle,
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Palette.green)),
                const SizedBox(height: 4),
                Text(S.t('tip${dayOfYear % count + 1}'), style: const TextStyle(fontSize: 15, height: 1.45)),
              ],
            ),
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
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 12, 8, 12),
        decoration: BoxDecoration(color: Palette.amberSoft, borderRadius: BorderRadius.circular(16)),
        child: Row(
          children: [
            Icon(icon, color: Palette.amberInk),
            const SizedBox(width: 12),
            Expanded(child: Text(text, style: const TextStyle(color: Palette.amberInk, fontWeight: FontWeight.w600))),
            if (action != null) action!,
          ],
        ),
      ),
    );
  }
}
