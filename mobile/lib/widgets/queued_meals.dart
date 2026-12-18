import 'package:flutter/material.dart';

import '../app.dart';
import '../offline/offline_queue.dart';
import '../screens/confirm_screen.dart';
import '../screens/messages.dart';
import '../strings.dart';

/// Open a queued photo that the server has analysed, to check it like any other scan.
Future<void> openQueued(BuildContext context, QueuedMeal meal) async {
  final state = AppScope.read(context).notifier!;
  final navigator = Navigator.of(context);
  try {
    final scan = await state.api.getScan(meal.scanId!);
    state.hideReadyNotice();
    await navigator.push(MaterialPageRoute(
      builder: (_) => ConfirmScreen(mealType: meal.mealType, scan: scan, queued: meal),
    ));
  } catch (e) {
    if (context.mounted) showError(context, e);
  }
}

Future<void> _askDelete(BuildContext context, QueuedMeal meal) async {
  final state = AppScope.read(context).notifier!;
  final yes = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      content: Text(S.deleteQueuedQuestion),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: Text(S.cancel)),
        FilledButton(
          key: const Key('confirm-delete-queued'),
          onPressed: () => Navigator.pop(context, true),
          child: Text(S.delete),
        ),
      ],
    ),
  );
  if (yes == true) await state.removeQueued(meal);
}

/// "Saved on phone": meals that wait to be sent, with a clock icon (D6.10).
class QueuedMeals extends StatelessWidget {
  const QueuedMeals({super.key});

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    final items = state.queue.items;
    if (items.isEmpty) return const SizedBox.shrink();
    return Column(
      key: const Key('queued-meals'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 12, bottom: 4),
          child: Text(S.queuedTitle, style: Theme.of(context).textTheme.titleMedium),
        ),
        for (final meal in items) _QueuedTile(meal: meal),
      ],
    );
  }
}

class _QueuedTile extends StatelessWidget {
  const _QueuedTile({required this.meal});

  final QueuedMeal meal;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final (IconData icon, String status) = switch (meal.status) {
      QueueStatus.waiting => (Icons.schedule, S.waitingToSend),
      QueueStatus.analysing => (Icons.hourglass_top, S.analysingQueued),
      QueueStatus.ready => (Icons.fact_check, S.readyToCheck),
      QueueStatus.failed => (Icons.error_outline, S.sendFailed),
    };
    final time = TimeOfDay.fromDateTime(meal.createdAt.toLocal()).format(context);
    final lines = [
      meal.error == null ? status : '$status: ${meal.error}',
      if (!meal.isScan) meal.foodNames.join(', '),
    ];
    return ListTile(
      key: Key('queued-${meal.id}'),
      leading: Icon(icon, // a clock while waiting (D6.10)
          color: meal.status == QueueStatus.failed ? theme.colorScheme.error : null),
      title: Text('${S.mealType(meal.mealType)} · $time'),
      subtitle: Text(lines.join('\n')),
      isThreeLine: lines.length > 1,
      onTap: meal.status == QueueStatus.ready ? () => openQueued(context, meal) : null,
      trailing: meal.status == QueueStatus.ready
          ? FilledButton(
              key: Key('open-queued-${meal.id}'),
              onPressed: () => openQueued(context, meal),
              child: Text(S.open),
            )
          : IconButton(
              key: Key('delete-queued-${meal.id}'),
              tooltip: S.delete,
              icon: const Icon(Icons.delete_outline),
              onPressed: () => _askDelete(context, meal),
            ),
    );
  }
}
