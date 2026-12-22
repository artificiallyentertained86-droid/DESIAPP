import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../app.dart';
import '../offline/offline_queue.dart';
import '../strings.dart';
import 'food_search_sheet.dart';
import 'messages.dart';
import 'result_screen.dart';

const gramsUnit = 'grams';

/// One food on the confirm screen, as the user is editing it.
class EditableItem {
  EditableItem({
    required this.food,
    required this.unit,
    required this.count,
    required this.grams,
    this.fatLevel,
    this.scanItemId,
    this.flagged = false,
    this.unknown = false,
  });

  /// A food the user added: its default portion, count 1.
  factory EditableItem.added(Food food) => EditableItem(
        food: food,
        unit: food.defaultPortion.unit,
        count: 1,
        grams: food.defaultPortion.grams,
      );

  /// A draft item from a scan, as the model gave it.
  factory EditableItem.fromScan(ScanItem item) => EditableItem(
        food: item.food,
        unit: item.portionUnit ?? gramsUnit,
        count: item.portionCount ?? 1,
        grams: item.grams,
        fatLevel: item.fatLevel,
        scanItemId: item.id,
        flagged: item.flagged,
        unknown: item.isUnknown,
      );

  Food food;
  String unit; // a portion unit of the food, or "grams"
  double count; // for portion units
  double grams; // for "grams"
  String? fatLevel;
  final String? scanItemId;
  bool flagged;
  bool unknown;

  Portion? get portion =>
      unit == gramsUnit ? null : food.portions.where((p) => p.unit == unit).firstOrNull;

  double get totalGrams => portion == null ? grams : portion!.grams * count;

  /// The words next to the stepper: "2 roti", "180 g".
  String get amountText => portion == null
      ? '${gramsText(grams)} g'
      : '${gramsText(count)} ${portion!.label} (${gramsText(totalGrams)} g)';

  void step(int direction) {
    if (portion == null) {
      grams = (grams + 10 * direction).clamp(10, 2000).toDouble();
    } else {
      count = (count + 0.5 * direction).clamp(0.5, 20).toDouble();
    }
  }

  void changeUnit(String value) {
    if (value == unit) return;
    if (value == gramsUnit) {
      grams = totalGrams.roundToDouble();
    } else {
      count = 1;
    }
    unit = value;
  }

  ItemInput toInput() => ItemInput(
        foodCode: food.code,
        grams: portion == null ? grams : null,
        portionUnit: portion?.unit,
        portionCount: portion == null ? null : count,
        fatLevel: food.fatAdjustable ? (fatLevel ?? 'medium') : null,
        scanItemId: scanItemId,
      );
}

/// Screen 5: the photo, one card per food with a portion stepper, "Add food", "Get result".
class ConfirmScreen extends StatefulWidget {
  const ConfirmScreen({
    super.key,
    required this.mealType,
    required this.scan,
    this.photo,
    this.queued,
  });

  final String mealType;
  final Scan? scan; // null: adding a meal without a photo
  final Uint8List? photo;

  /// The offline-queue entry this scan came from; removed once the meal is saved.
  final QueuedMeal? queued;

  @override
  State<ConfirmScreen> createState() => _ConfirmScreenState();
}

class _ConfirmScreenState extends State<ConfirmScreen> {
  late final List<EditableItem> _items =
      widget.scan?.items.map(EditableItem.fromScan).toList() ?? [];
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    // Nothing found (no photo, not food, unreadable): open search straight away (section 9).
    if (_items.isEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _addFood();
      });
    }
  }

  Future<void> _addFood() async {
    final food = await showFoodSearch(context);
    if (food != null && mounted) setState(() => _items.add(EditableItem.added(food)));
  }

  Future<void> _replaceFood(EditableItem item) async {
    final food = await showFoodSearch(context);
    if (food == null || !mounted) return;
    setState(() {
      item.food = food;
      item.unit = food.defaultPortion.unit;
      item.count = 1;
      item.unknown = false;
      item.flagged = false;
    });
  }

  Future<Meal> _send({required bool save}) async {
    final state = AppScope.read(context).notifier!;
    final items = _items.map((i) => i.toInput()).toList();
    final scan = widget.scan;
    final meal = scan == null
        ? await state.api.logManual(widget.mealType, items, save: save)
        : await state.api.confirmScan(scan.id, items, save: save, mealType: widget.mealType);
    if (save && widget.queued != null) await state.removeQueued(widget.queued!);
    return meal;
  }

  /// "Wrong result?" from the result screen: the items as they were checked (D8.11).
  Future<void> _report(String reason, String? comment) =>
      AppScope.read(context).notifier!.api.reportResult(
            scanId: widget.scan?.id,
            mealType: widget.mealType,
            items: _items.map((i) => i.toInput()).toList(),
            reason: reason,
            comment: comment,
          );

  /// No internet while adding a meal by hand: save it on the phone, send it later (D6.12).
  Future<void> _saveOffline() async {
    final state = AppScope.read(context).notifier!;
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.of(context);
    await state.queueManual(
      widget.mealType,
      _items.map((i) => i.toInput()).toList(),
      _items.map((i) => i.food.name).toList(),
    );
    messenger.showSnackBar(SnackBar(content: Text(S.mealSavedOffline)));
    navigator.popUntil((route) => route.isFirst);
  }

  Future<void> _getResult() async {
    if (_items.isEmpty) {
      showError(context, ApiException(422, 'empty', S.addAtLeastOne));
      return;
    }
    setState(() => _busy = true);
    try {
      final preview = await _send(save: false);
      if (!mounted) return;
      Navigator.of(context).push(MaterialPageRoute(
        builder: (_) => ResultScreen(
          meal: preview,
          onSave: () => _send(save: true),
          onReport: _report,
        ),
      ));
    } on ApiException catch (e) {
      if (e.isNetwork && widget.scan == null && mounted) {
        await _saveOffline();
      } else if (mounted) {
        showError(context, e);
      }
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scan = widget.scan;
    return Scaffold(
      appBar: AppBar(title: Text('${S.confirmTitle} · ${S.mealType(widget.mealType)}')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 120),
        children: [
          if (widget.photo != null)
            ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: Image.memory(widget.photo!, height: 180, fit: BoxFit.cover),
            ),
          if (scan != null && scan.notFood) _Notice(S.notFood),
          if (scan != null && scan.items.isEmpty && !scan.notFood) _Notice(S.manualEntry),
          for (final (index, item) in _items.indexed)
            _ItemCard(
              key: ValueKey(item),
              index: index,
              item: item,
              onChanged: () => setState(() {}),
              onRemove: () => setState(() => _items.remove(item)),
              onReplace: () => _replaceFood(item),
            ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            key: const Key('add-food'),
            icon: const Icon(Icons.add),
            label: Text(S.addFood),
            onPressed: _busy ? null : _addFood,
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: SizedBox(
            height: 56,
            child: FilledButton(
              key: const Key('get-result'),
              onPressed: _busy || _items.isEmpty ? null : _getResult,
              child: _busy
                  ? const CircularProgressIndicator()
                  : Text(S.getResult, style: TextStyle(fontSize: 18)),
            ),
          ),
        ),
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Card(
      color: Theme.of(context).colorScheme.secondaryContainer,
      child: Padding(padding: const EdgeInsets.all(16), child: Text(text)),
    );
  }
}

class _ItemCard extends StatelessWidget {
  const _ItemCard({
    super.key,
    required this.index,
    required this.item,
    required this.onChanged,
    required this.onRemove,
    required this.onReplace,
  });

  final int index;
  final EditableItem item;
  final VoidCallback onChanged;
  final VoidCallback onRemove;
  final VoidCallback onReplace;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.only(top: 12),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(item.food.name, style: theme.textTheme.titleMedium)),
                IconButton(
                  key: Key('remove-$index'),
                  tooltip: S.removeFood,
                  icon: const Icon(Icons.delete_outline),
                  onPressed: onRemove,
                ),
              ],
            ),
            Wrap(
              spacing: 6,
              children: [
                if (item.flagged)
                  Chip(
                    key: Key('check-$index'),
                    avatar: const Icon(Icons.visibility, size: 18),
                    label: Text(S.checkThis),
                    backgroundColor: const Color(0xFFFFF3C4),
                  ),
                if (!item.food.verified) Chip(label: Text(S.estimated)),
              ],
            ),
            if (item.unknown)
              TextButton.icon(
                icon: const Icon(Icons.search),
                label: Text(S.notRecognised),
                onPressed: onReplace,
              ),
            const SizedBox(height: 4),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final portion in item.food.portions)
                  ChoiceChip(
                    key: Key('unit-$index-${portion.unit}'),
                    label: Text(portion.label),
                    selected: item.unit == portion.unit,
                    onSelected: (_) {
                      item.changeUnit(portion.unit);
                      onChanged();
                    },
                  ),
                ChoiceChip(
                  key: Key('unit-$index-grams'),
                  label: Text(S.grams),
                  selected: item.unit == gramsUnit,
                  onSelected: (_) {
                    item.changeUnit(gramsUnit);
                    onChanged();
                  },
                ),
              ],
            ),
            Row(
              children: [
                IconButton.filledTonal(
                  key: Key('minus-$index'),
                  icon: const Icon(Icons.remove),
                  onPressed: () {
                    item.step(-1);
                    onChanged();
                  },
                ),
                Expanded(
                  child: Text(
                    item.amountText,
                    key: Key('amount-$index'),
                    textAlign: TextAlign.center,
                    style: theme.textTheme.titleMedium,
                  ),
                ),
                IconButton.filledTonal(
                  key: Key('plus-$index'),
                  icon: const Icon(Icons.add),
                  onPressed: () {
                    item.step(1);
                    onChanged();
                  },
                ),
              ],
            ),
            if (item.food.fatAdjustable)
              Row(
                children: [
                  Text('${S.oil}: '),
                  Expanded(
                    child: Wrap(
                      spacing: 6,
                      children: [
                        for (final (level, label) in [
                          ('low', S.oilLow),
                          ('medium', S.oilMedium),
                          ('high', S.oilHigh),
                        ])
                          ChoiceChip(
                            key: Key('oil-$index-$level'),
                            label: Text(label),
                            selected: (item.fatLevel ?? 'medium') == level,
                            onSelected: (_) {
                              item.fatLevel = level;
                              onChanged();
                            },
                          ),
                      ],
                    ),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }
}
