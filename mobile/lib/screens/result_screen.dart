import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
import '../theme.dart';
import '../widgets/charts.dart';
import '../widgets/report_sheet.dart';
import '../widgets/verdict.dart';
import 'messages.dart';

/// Screen 6: the verdict badge with words, numbers, reasons, one swap, notes, "Save to diary".
class ResultScreen extends StatefulWidget {
  const ResultScreen({super.key, required this.meal, required this.onSave, this.onReport});

  final Meal meal;

  /// Sends the same meal again with save: true.
  final Future<Meal> Function() onSave;

  /// "Wrong result?" (D8.11); no button when null.
  final SendReport? onReport;

  @override
  State<ResultScreen> createState() => _ResultScreenState();
}

class _ResultScreenState extends State<ResultScreen> {
  bool _busy = false;

  Future<void> _save() async {
    final state = AppScope.read(context).notifier!;
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    try {
      await widget.onSave();
      state.mealsChanged();
      messenger.showSnackBar(SnackBar(content: Text(S.saved)));
      navigator.popUntil((route) => route.isFirst);
    } catch (e) {
      if (mounted) {
        setState(() => _busy = false);
        showError(context, e);
      }
    }
  }

  Future<void> _report() async {
    final messenger = ScaffoldMessenger.of(context);
    if (await showReportSheet(context, widget.onReport!)) {
      messenger.showSnackBar(SnackBar(content: Text(S.reportThanks)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final meal = widget.meal;
    final v = meal.verdict;
    final theme = Theme.of(context);
    final notes = [
      for (var i = 0; i < v.notes.length; i++)
        if (v.noteCodes[i] != 'footer') (v.noteCodes[i], v.notes[i]),
    ];
    final footer = v.noteCodes.contains('footer') ? v.notes[v.noteCodes.indexOf('footer')] : null;

    return Scaffold(
      appBar: AppBar(title: Text('${S.resultTitle} · ${S.mealType(meal.mealType)}')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          VerdictBadge(verdict: v),
          for (final reason in v.reasons)
            ListTile(
              leading: Icon(verdictIcon(v.code), color: verdictColor(v.code)),
              title: Text(reason, key: const Key('reason')),
              contentPadding: EdgeInsets.zero,
            ),
          const SizedBox(height: 8),
          _TotalCalories(meal: meal),
          const SizedBox(height: 14),
          _Macros(meal: meal),
          const SizedBox(height: 14),
          _FoodTable(meal: meal),
          if (v.swap != null) ...[
            const SizedBox(height: 14),
            Panel(
              key: const Key('swap'),
              color: Palette.greenSoft,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.swap_horiz, color: Palette.green),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(S.tryThis, style: const TextStyle(fontWeight: FontWeight.w700, color: Palette.green)),
                        const SizedBox(height: 4),
                        Text(v.swap!, style: const TextStyle(height: 1.4)),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ],
          for (final (code, text) in notes)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Panel(
                key: Key('note-$code'),
                color: code == 'hypo_help' ? theme.colorScheme.errorContainer : const Color(0xFFECE7DC),
                padding: const EdgeInsets.all(14),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(code == 'hypo_help' ? Icons.health_and_safety : Icons.info_outline),
                    const SizedBox(width: 12),
                    Expanded(child: Text(text, style: const TextStyle(height: 1.4))),
                  ],
                ),
              ),
            ),
          const SizedBox(height: 20),
          SizedBox(
            height: 58,
            child: FilledButton.icon(
              key: const Key('save'),
              icon: const Icon(Icons.bookmark_add_outlined),
              label: Text(S.saveToDiary, style: const TextStyle(fontSize: 18)),
              onPressed: _busy ? null : _save,
            ),
          ),
          if (widget.onReport != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: TextButton.icon(
                key: const Key('wrong-result'),
                icon: const Icon(Icons.flag_outlined),
                label: Text(S.wrongResult),
                onPressed: _busy ? null : _report,
              ),
            ),
          if (footer != null)
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: Text(
                footer,
                key: const Key('footer'),
                textAlign: TextAlign.center,
                style: theme.textTheme.bodySmall,
              ),
            ),
        ],
      ),
    );
  }
}

/// Total calories, against the meal's budget, and what is left of the day.
class _TotalCalories extends StatelessWidget {
  const _TotalCalories({required this.meal});

  final Meal meal;

  @override
  Widget build(BuildContext context) {
    final range = meal.verdict.kcalRange;
    final budget = meal.budgetKcal;
    return Panel(
      key: const Key('total-kcal'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(S.totalCalories, style: const TextStyle(fontWeight: FontWeight.w700, color: Palette.muted)),
          const SizedBox(height: 6),
          if (range != null)
            Text('${S.about} ${range[0]} – ${range[1]} kcal',
                style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: Palette.green))
          else
            Text.rich(TextSpan(children: [
              TextSpan(
                  text: '${meal.kcal}',
                  style: const TextStyle(fontSize: 44, fontWeight: FontWeight.w800, color: Palette.green, height: 1)),
              const TextSpan(text: ' kcal', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
            ])),
          if (budget != null && budget > 0) ...[
            const SizedBox(height: 8),
            Text(S.fill(S.ofMealBudget, {'n': budget, 'meal': S.mealType(meal.mealType).toLowerCase()}),
                style: const TextStyle(fontSize: 14, color: Palette.muted)),
            const SizedBox(height: 8),
            ThinBar(value: meal.kcal / budget, color: Palette.green, track: Palette.greenSoft, height: 10),
          ],
          if (meal.kcalLeft != null || meal.carbsLeft != null) ...[
            const SizedBox(height: 12),
            Text(
              '${[
                if (meal.kcalLeft != null) '${meal.kcalLeft} kcal',
                if (meal.carbsLeft != null) '${meal.carbsLeft} g ${S.carbs.toLowerCase()}',
              ].join(' · ')} ${S.leftToday}',
              style: const TextStyle(fontSize: 14, color: Palette.muted),
            ),
          ],
        ],
      ),
    );
  }
}

/// Carbs, protein and fat in grams and as shares of the calories; then sugar, fibre, sodium.
class _Macros extends StatelessWidget {
  const _Macros({required this.meal});

  final Meal meal;

  @override
  Widget build(BuildContext context) {
    final shares = calorieShares(meal.carbs, meal.protein, meal.fat);
    final carbsRange = meal.verdict.carbsRange;
    Widget part(String name, String grams, int share, Color color) => Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(children: [
                Container(width: 10, height: 10, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
                const SizedBox(width: 6),
                Flexible(
                  child: Text(name, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Palette.muted)),
                ),
              ]),
              const SizedBox(height: 2),
              FittedBox(
                fit: BoxFit.scaleDown,
                alignment: AlignmentDirectional.centerStart,
                child: Text(grams, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
              ),
              Text(S.fill(S.shareOfCalories, {'n': share}), style: const TextStyle(fontSize: 12, color: Palette.muted)),
            ],
          ),
        );
    return Panel(
      key: const Key('macros'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(S.carbsProteinFat, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 12),
          MacroBar(carbs: meal.carbs, protein: meal.protein, fat: meal.fat),
          const SizedBox(height: 12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              part(
                S.carbs,
                carbsRange == null ? '${gramsText(meal.carbs)} g' : '${S.about} ${carbsRange[0]} – ${carbsRange[1]} g',
                shares.carbs,
                Palette.carbs,
              ),
              const SizedBox(width: 8),
              part(S.protein, '${gramsText(meal.protein)} g', shares.protein, Palette.protein),
              const SizedBox(width: 8),
              part(S.fat, '${gramsText(meal.fat)} g', shares.fat, Palette.fat),
            ],
          ),
          const Divider(height: 24),
          Wrap(
            spacing: 16,
            runSpacing: 4,
            children: [
              Text('${S.sugar} ${gramsText(meal.sugar)} g'),
              Text('${S.fibre} ${gramsText(meal.fiber)} g'),
              Text('${S.sodium} ${meal.sodium} mg'),
            ],
          ),
        ],
      ),
    );
  }
}

/// Each food with its serving, calories, carbs, protein and fat, and the total.
class _FoodTable extends StatelessWidget {
  const _FoodTable({required this.meal});

  final Meal meal;

  @override
  Widget build(BuildContext context) {
    const head = TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Palette.muted);
    const bold = TextStyle(fontSize: 14, fontWeight: FontWeight.w800);
    TableRow row(List<Widget> cells, {bool line = true}) => TableRow(
          decoration: line ? const BoxDecoration(border: Border(bottom: BorderSide(color: Color(0xFFECE7DC)))) : null,
          children: [
            for (final (i, cell) in cells.indexed)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 2),
                child: Align(alignment: i == 0 ? AlignmentDirectional.centerStart : AlignmentDirectional.centerEnd, child: cell),
              ),
          ],
        );
    String g(double value) => '${value.round()} g';
    final anyMine = meal.items.any((i) => i.isMine);
    return Panel(
      key: const Key('food-table'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(S.foodByFood, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          Table(
            columnWidths: const {
              0: FlexColumnWidth(3.2),
              1: FlexColumnWidth(1.3),
              2: FlexColumnWidth(1.3),
              3: FlexColumnWidth(1.4),
              4: FlexColumnWidth(1.2),
            },
            defaultVerticalAlignment: TableCellVerticalAlignment.top,
            children: [
              row([
                Text(S.food, style: head),
                const Text('kcal', style: head),
                Text(S.carbs, style: head),
                Text(S.protein, style: head),
                Text(S.fat, style: head),
              ]),
              for (final item in meal.items)
                row([
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(item.name, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
                      Text(
                        item.isMine
                            ? '${gramsText(item.grams)} g · ${S.myFoodTag}'
                            : item.verified
                                ? '${gramsText(item.grams)} g'
                                : '${gramsText(item.grams)} g · ${S.estimated}',
                        style: TextStyle(
                            fontSize: 12, color: item.isMine ? Palette.amberInk : Palette.muted),
                      ),
                    ],
                  ),
                  Text('${item.kcal}'),
                  Text(g(item.carbs)),
                  Text(g(item.protein)),
                  Text(g(item.fat)),
                ]),
              row([
                Text(S.total, style: bold),
                Text('${meal.kcal}', style: bold),
                Text(g(meal.carbs), style: bold),
                Text(g(meal.protein), style: bold),
                Text(g(meal.fat), style: bold),
              ], line: false),
            ],
          ),
          const SizedBox(height: 8),
          Text(anyMine ? '${S.valuesNote} ${S.myValuesNote}' : S.valuesNote,
              style: const TextStyle(fontSize: 13, color: Palette.muted, height: 1.4)),
        ],
      ),
    );
  }
}
