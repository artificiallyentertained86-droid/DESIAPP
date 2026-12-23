import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
import '../theme.dart';
import 'messages.dart';
import 'my_food_sheet.dart';

/// My foods (D9.1): the foods this user typed in. They appear in search; removing one keeps
/// the meals already saved with it.
class MyFoodsScreen extends StatefulWidget {
  const MyFoodsScreen({super.key});

  @override
  State<MyFoodsScreen> createState() => _MyFoodsScreenState();
}

class _MyFoodsScreenState extends State<MyFoodsScreen> {
  List<Food>? _foods;
  Object? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    final state = AppScope.read(context).notifier!;
    try {
      final foods = await state.api.myFoods(state.language);
      if (mounted) setState(() => _foods = foods);
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  Future<void> _add() async {
    final food = await showMyFoodSheet(context);
    if (food != null) await _load();
  }

  Future<void> _remove(Food food) async {
    final state = AppScope.read(context).notifier!;
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        content: Text(S.fill(S.removeMyFoodQuestion, {'food': food.name})),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(S.cancel)),
          FilledButton(
            key: const Key('confirm-remove-food'),
            onPressed: () => Navigator.pop(context, true),
            child: Text(S.delete),
          ),
        ],
      ),
    );
    if (yes != true) return;
    try {
      await state.removeMyFood(food.code);
      await _load();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final foods = _foods;
    return Scaffold(
      appBar: AppBar(title: Text(S.myFoods)),
      floatingActionButton: FloatingActionButton.extended(
        key: const Key('add-my-food'),
        onPressed: _add,
        icon: const Icon(Icons.add),
        label: Text(S.addMyFood),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 96),
        children: [
          Text(S.myFoodsIntro, style: const TextStyle(color: Palette.muted, height: 1.4)),
          const SizedBox(height: 12),
          if (_error != null) ...[
            Text(errorText(_error!)),
            TextButton(onPressed: _load, child: Text(S.tryAgain)),
          ],
          if (foods == null && _error == null) const Center(child: CircularProgressIndicator()),
          if (foods != null && foods.isEmpty) Panel(child: Text(S.noMyFoods)),
          for (final food in foods ?? const <Food>[])
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Panel(
                key: Key('my-food-${food.code}'),
                padding: const EdgeInsets.fromLTRB(16, 10, 6, 10),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(food.name, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                          Text(
                            '1 ${food.defaultPortion.label} (${gramsText(food.defaultPortion.grams)} g) · '
                            '${(food.kcalPer100 * food.defaultPortion.grams / 100).round()} kcal · '
                            '${gramsText((food.carbsPer100 * food.defaultPortion.grams / 100).roundToDouble())} g '
                            '${S.carbs.toLowerCase()}',
                            style: const TextStyle(fontSize: 13, color: Palette.muted),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      key: Key('remove-my-food-${food.code}'),
                      tooltip: S.delete,
                      icon: const Icon(Icons.delete_outline),
                      onPressed: () => _remove(food),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}
