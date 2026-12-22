import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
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
    final kcal = v.kcalRange == null
        ? '${meal.kcal} kcal'
        : '${S.about} ${v.kcalRange![0]} – ${v.kcalRange![1]} kcal';
    final carbs = v.carbsRange == null
        ? '${gramsText(meal.carbs)} g'
        : '${S.about} ${v.carbsRange![0]} – ${v.carbsRange![1]} g';
    final notes = [
      for (var i = 0; i < v.notes.length; i++)
        if (v.noteCodes[i] != 'footer') (v.noteCodes[i], v.notes[i]),
    ];
    final footer = v.noteCodes.contains('footer') ? v.notes[v.noteCodes.indexOf('footer')] : null;

    return Scaffold(
      appBar: AppBar(title: Text('${S.resultTitle} · ${S.mealType(meal.mealType)}')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          VerdictBadge(verdict: v),
          const SizedBox(height: 16),
          _Numbers(rows: [
            (Icons.local_fire_department, kcal, meal.kcalLeft == null ? null : '${meal.kcalLeft} kcal ${S.leftToday}'),
            (Icons.grain, '$carbs ${S.carbs.toLowerCase()}', meal.carbsLeft == null ? null : '${meal.carbsLeft} g ${S.leftToday}'),
            (Icons.cake_outlined, '${gramsText(meal.sugar)} g ${S.sugar.toLowerCase()}', null),
          ]),
          const SizedBox(height: 8),
          for (final reason in v.reasons)
            ListTile(
              leading: Icon(verdictIcon(v.code), color: verdictColor(v.code)),
              title: Text(reason, key: const Key('reason')),
              contentPadding: EdgeInsets.zero,
            ),
          if (v.swap != null)
            Card(
              key: const Key('swap'),
              color: theme.colorScheme.primaryContainer,
              child: ListTile(
                leading: const Icon(Icons.swap_horiz),
                title: Text(S.tryThis),
                subtitle: Text(v.swap!),
              ),
            ),
          for (final (code, text) in notes)
            Card(
              key: Key('note-$code'),
              color: code == 'hypo_help'
                  ? theme.colorScheme.errorContainer
                  : theme.colorScheme.surfaceContainerHigh,
              child: ListTile(
                leading: Icon(code == 'hypo_help' ? Icons.health_and_safety : Icons.info_outline),
                title: Text(text),
              ),
            ),
          const SizedBox(height: 16),
          SizedBox(
            height: 56,
            child: FilledButton.icon(
              key: const Key('save'),
              icon: const Icon(Icons.bookmark_add_outlined),
              label: Text(S.saveToDiary, style: TextStyle(fontSize: 18)),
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

class _Numbers extends StatelessWidget {
  const _Numbers({required this.rows});

  final List<(IconData, String, String?)> rows;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Column(
        children: [
          for (final (icon, main, left) in rows)
            ListTile(
              leading: Icon(icon),
              title: Text(main, style: theme.textTheme.titleMedium),
              subtitle: left == null ? null : Text(left),
            ),
        ],
      ),
    );
  }
}
