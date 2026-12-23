import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../app.dart';
import '../offline/offline_queue.dart';
import '../strings.dart';
import '../theme.dart';
import 'food_search_sheet.dart';
import 'messages.dart';
import 'my_food_sheet.dart';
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

  // What this item adds to the meal, worked out on the phone as the server does (D3.6: oil
  // changes fat by -4 or +5 g per 100 g). The result screen shows the server's own numbers.
  double get _fatChange => !food.fatAdjustable
      ? 0.0
      : switch (fatLevel ?? 'medium') {
          'low' => -4.0,
          'high' => 5.0,
          _ => 0.0,
        };
  double get _fatPer100 => (food.fatPer100 + _fatChange).clamp(0, 100).toDouble();
  double get kcal => totalGrams / 100 * (food.kcalPer100 + 9 * (_fatPer100 - food.fatPer100));
  double get carbs => totalGrams / 100 * food.carbsPer100;
  double get protein => totalGrams / 100 * food.proteinPer100;
  double get fat => totalGrams / 100 * _fatPer100;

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
    _use(item, await showFoodSearch(context));
  }

  /// Not recognised: type the food's name and values (D9.1).
  Future<void> _typeFood(EditableItem item) async {
    _use(item, await showMyFoodSheet(context, category: item.food.category));
  }

  void _use(EditableItem item, Food? food) {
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
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 120),
        children: [
          if (widget.photo != null)
            ClipRRect(
              borderRadius: BorderRadius.circular(20),
              child: Image.memory(widget.photo!, height: 180, fit: BoxFit.cover),
            ),
          if (_items.isNotEmpty) ...[
            const SizedBox(height: 14),
            _MealTotal(items: _items),
          ],
          if (scan != null && scan.notFood) _Notice(S.notFood),
          if (scan != null && scan.items.isEmpty && !scan.notFood) _Notice(S.manualEntry),
          if (scan != null && scan.items.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 14),
              child: Text(S.checkHint, style: const TextStyle(color: Palette.muted, height: 1.4)),
            ),
          for (final (index, item) in _items.indexed)
            _ItemCard(
              key: ValueKey(item),
              index: index,
              item: item,
              onChanged: () => setState(() {}),
              onRemove: () => setState(() => _items.remove(item)),
              onReplace: () => _replaceFood(item),
              onType: () => _typeFood(item),
            ),
          const SizedBox(height: 14),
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
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
          child: SizedBox(
            height: 58,
            child: FilledButton(
              key: const Key('get-result'),
              style: FilledButton.styleFrom(backgroundColor: Palette.saffron),
              onPressed: _busy || _items.isEmpty ? null : _getResult,
              child: _busy
                  ? const CircularProgressIndicator()
                  : Text(S.getResult, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
            ),
          ),
        ),
      ),
    );
  }
}

/// "Meal total so far": calories, carbs, protein and fat of the items as they are now.
class _MealTotal extends StatelessWidget {
  const _MealTotal({required this.items});

  final List<EditableItem> items;

  @override
  Widget build(BuildContext context) {
    double sum(double Function(EditableItem) part) => items.fold<double>(0, (a, i) => a + part(i));
    Widget tile(String value, String label) => Expanded(
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
            decoration: BoxDecoration(color: const Color(0x1FFFFFFF), borderRadius: BorderRadius.circular(12)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(value, style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w800)),
                Text(label, style: const TextStyle(color: Color(0xE6FFFFFF), fontSize: 12)),
              ],
            ),
          ),
        );
    return Container(
      key: const Key('meal-total'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: Palette.green, borderRadius: BorderRadius.circular(18)),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Text(S.mealTotalSoFar,
                    style: const TextStyle(color: Color(0xE6FFFFFF), fontWeight: FontWeight.w600)),
              ),
              Text('${sum((i) => i.kcal).round()} kcal',
                  style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w800)),
            ],
          ),
          const SizedBox(height: 10),
          Row(children: [
            tile('${sum((i) => i.carbs).round()} g', S.carbs),
            const SizedBox(width: 8),
            tile('${sum((i) => i.protein).round()} g', S.protein),
            const SizedBox(width: 8),
            tile('${sum((i) => i.fat).round()} g', S.fat),
          ]),
        ],
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Panel(color: Palette.amberSoft, child: Text(text, style: const TextStyle(color: Palette.amberInk))),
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
    required this.onType,
  });

  final int index;
  final EditableItem item;
  final VoidCallback onChanged;
  final VoidCallback onRemove;
  final VoidCallback onReplace;
  final VoidCallback onType;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    Widget macro(String value, String label) => Expanded(
          child: Column(
            children: [
              Text(value, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
              Text(label, style: const TextStyle(fontSize: 12, color: Palette.muted)),
            ],
          ),
        );
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Panel(
        color: item.unknown ? Palette.amberSoft : Palette.card,
        padding: const EdgeInsets.fromLTRB(16, 10, 8, 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(item.food.name, style: theme.textTheme.titleMedium)),
                TextButton(key: Key('change-$index'), onPressed: onReplace, child: Text(S.changeFood)),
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
                if (item.food.isMine)
                  Chip(label: Text(S.myFoodTag))
                else if (!item.food.verified)
                  Chip(label: Text(S.estimated)),
              ],
            ),
            if (item.unknown) ...[
              Padding(
                padding: const EdgeInsets.only(right: 8, bottom: 8),
                child: Text(
                  S.fill(S.notSureAbout, {'food': item.food.name}),
                  style: const TextStyle(color: Palette.amberInk, height: 1.4),
                ),
              ),
              Padding(
                padding: const EdgeInsets.only(right: 8, bottom: 8),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    OutlinedButton.icon(
                      key: Key('search-$index'),
                      icon: const Icon(Icons.search),
                      label: Text(S.searchFoodList),
                      onPressed: onReplace,
                    ),
                    const SizedBox(height: 8),
                    FilledButton.icon(
                      key: Key('type-$index'),
                      style: FilledButton.styleFrom(backgroundColor: const Color(0xFF8A5A00)),
                      icon: const Icon(Icons.edit_note),
                      label: Text(S.typeNameAndValues),
                      onPressed: onType,
                    ),
                  ],
                ),
              ),
            ],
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
            const SizedBox(height: 8),
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: Row(
                key: Key('macros-$index'),
                children: [
                  macro('${item.kcal.round()}', 'kcal'),
                  macro('${item.carbs.round()} g', S.carbs.toLowerCase()),
                  macro('${item.protein.round()} g', S.protein.toLowerCase()),
                  macro('${item.fat.round()} g', S.fat.toLowerCase()),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
