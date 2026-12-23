import 'package:flutter/material.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
import '../theme.dart';
import 'messages.dart';

const foodCategories = [
  'breads',
  'rice_dishes',
  'daal_legumes',
  'meat_curries',
  'vegetables',
  'snacks',
  'sweets',
  'drinks',
  'breakfast',
  'fruit',
  'extras',
];

/// "Type the food and its values" (D9.1, D9.2): for a food the app did not recognise or the
/// list does not have. Saved to My foods; returns the new food, or null when closed.
Future<Food?> showMyFoodSheet(BuildContext context, {String? name, String? category}) {
  return showModalBottomSheet<Food>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
    builder: (_) => FractionallySizedBox(
      heightFactor: 0.94,
      child: MyFoodForm(name: name, category: category),
    ),
  );
}

class MyFoodForm extends StatefulWidget {
  const MyFoodForm({super.key, this.name, this.category});

  final String? name;
  final String? category;

  @override
  State<MyFoodForm> createState() => _MyFoodFormState();
}

class _MyFoodFormState extends State<MyFoodForm> {
  late final _name = TextEditingController(text: widget.name ?? '');
  final _count = TextEditingController(text: '1');
  final _serving = TextEditingController();
  final _grams = TextEditingController();
  final _kcal = TextEditingController();
  final _carbs = TextEditingController();
  final _protein = TextEditingController();
  final _fat = TextEditingController();
  final _sugar = TextEditingController();
  final _fiber = TextEditingController();
  late String _category =
      foodCategories.contains(widget.category) ? widget.category! : 'snacks';
  bool _share = true;
  bool _busy = false;
  bool _tried = false; // show missing fields only after the first try

  List<TextEditingController> get _all =>
      [_name, _count, _serving, _grams, _kcal, _carbs, _protein, _fat, _sugar, _fiber];

  @override
  void dispose() {
    for (final c in _all) {
      c.dispose();
    }
    super.dispose();
  }

  static double? _number(TextEditingController c) =>
      double.tryParse(c.text.trim().replaceAll(',', '.'));

  /// The food as typed, or null while something needed is missing or wrong.
  MyFoodInput? get _input {
    final count = _number(_count), grams = _number(_grams), kcal = _number(_kcal);
    final carbs = _number(_carbs), protein = _number(_protein), fat = _number(_fat);
    final sugar = _sugar.text.trim().isEmpty ? 0.0 : _number(_sugar);
    final fiber = _fiber.text.trim().isEmpty ? 0.0 : _number(_fiber);
    if (_name.text.trim().isEmpty || _serving.text.trim().isEmpty) return null;
    if (count == null || count <= 0 || grams == null || grams <= 0) return null;
    if (kcal == null || carbs == null || protein == null || fat == null) return null;
    if (sugar == null || fiber == null || sugar > carbs) return null;
    if ([kcal, carbs, protein, fat, sugar, fiber].any((v) => v < 0)) return null;
    return MyFoodInput(
      name: _name.text.trim(),
      category: _category,
      servingName: _serving.text.trim(),
      servingCount: count,
      grams: grams,
      kcal: kcal,
      carbs: carbs,
      protein: protein,
      fat: fat,
      sugar: sugar,
      fiber: fiber,
      shareWithDietitian: _share,
    );
  }

  Future<void> _save() async {
    final input = _input;
    if (input == null) {
      setState(() => _tried = true);
      return;
    }
    final state = AppScope.read(context).notifier!;
    final navigator = Navigator.of(context);
    setState(() => _busy = true);
    try {
      final food = await state.addMyFood(input);
      navigator.pop(food);
    } catch (e) {
      if (mounted) {
        setState(() => _busy = false);
        showError(context, e);
      }
    }
  }

  Widget _field(String key, TextEditingController controller, String label,
      {bool number = true, bool optional = false, String? hint}) {
    final empty = controller.text.trim().isEmpty;
    final bad = number && !empty && _number(controller) == null;
    return TextField(
      key: Key('my-food-$key'),
      controller: controller,
      keyboardType: number ? const TextInputType.numberWithOptions(decimal: true) : TextInputType.text,
      textInputAction: TextInputAction.next,
      onChanged: (_) => setState(() {}),
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        errorText: bad
            ? S.numberNeeded
            : _tried && empty && !optional
                ? S.fieldNeeded
                : null,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final input = _input;
    final carbs = _number(_carbs), protein = _number(_protein), fat = _number(_fat);
    final sugar = _number(_sugar);
    final parts = (carbs != null && protein != null && fat != null)
        ? 4 * carbs + 4 * protein + 9 * fat + 2 * (_number(_fiber) ?? 0.0)
        : null;
    final kcal = _number(_kcal);

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 12, 8, 0),
            child: Row(
              children: [
                Expanded(child: Text(S.myFoodTitle, style: theme.textTheme.titleLarge)),
                IconButton(
                  tooltip: S.close,
                  icon: const Icon(Icons.close),
                  onPressed: () => Navigator.of(context).pop(),
                ),
              ],
            ),
          ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
              children: [
                _field('name', _name, S.foodName, number: false, hint: S.foodNameHint),
                const SizedBox(height: 14),
                DropdownButtonFormField<String>(
                  key: const Key('my-food-category'),
                  initialValue: _category,
                  decoration: InputDecoration(labelText: S.foodGroup, helperText: S.foodGroupHelp),
                  items: [
                    for (final c in foodCategories) DropdownMenuItem(value: c, child: Text(S.category(c))),
                  ],
                  onChanged: (v) => setState(() => _category = v ?? _category),
                ),
                const SizedBox(height: 14),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: _field('count', _count, S.howMany)),
                    const SizedBox(width: 10),
                    Expanded(flex: 2, child: _field('serving', _serving, S.servingName, number: false, hint: S.servingHint)),
                  ],
                ),
                const SizedBox(height: 14),
                _field('grams', _grams, S.weightGrams, hint: S.weightHint),
                const SizedBox(height: 20),
                Text(S.valuesForServing, style: theme.textTheme.titleMedium),
                const SizedBox(height: 4),
                Text(S.valuesHint, style: const TextStyle(color: Palette.muted, fontSize: 14)),
                const SizedBox(height: 12),
                Row(children: [
                  Expanded(child: _field('kcal', _kcal, S.calories)),
                  const SizedBox(width: 10),
                  Expanded(child: _field('carbs', _carbs, S.carbsGrams)),
                ]),
                const SizedBox(height: 12),
                Row(children: [
                  Expanded(child: _field('protein', _protein, S.proteinGrams)),
                  const SizedBox(width: 10),
                  Expanded(child: _field('fat', _fat, S.fatGrams)),
                ]),
                const SizedBox(height: 12),
                Row(children: [
                  Expanded(child: _field('sugar', _sugar, S.sugarGrams, optional: true)),
                  const SizedBox(width: 10),
                  Expanded(child: _field('fiber', _fiber, S.fiberGrams, optional: true)),
                ]),
                if (sugar != null && carbs != null && sugar > carbs) ...[
                  const SizedBox(height: 8),
                  Text(S.sugarMoreThanCarbs, style: TextStyle(color: theme.colorScheme.error)),
                ],
                if (parts != null && kcal != null) ...[
                  const SizedBox(height: 14),
                  _AddsUp(ok: input?.addsUp ?? ((parts - kcal).abs() <= 25 || (parts - kcal).abs() <= kcal * 0.15),
                      parts: parts.round(), kcal: kcal.round()),
                ],
                const SizedBox(height: 10),
                CheckboxListTile(
                  key: const Key('my-food-share'),
                  value: _share,
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: Text(S.shareWithDietitian),
                  onChanged: (v) => setState(() => _share = v ?? false),
                ),
                const SizedBox(height: 4),
                Text(S.myFoodPrivacy, style: const TextStyle(fontSize: 13, color: Palette.muted)),
              ],
            ),
          ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
              child: SizedBox(
                width: double.infinity,
                height: 56,
                child: FilledButton(
                  key: const Key('my-food-save'),
                  onPressed: _busy ? null : _save,
                  child: _busy
                      ? const CircularProgressIndicator()
                      : Text(S.saveThisFood, style: const TextStyle(fontSize: 18)),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// "These add up" or "Check the numbers", from carbs × 4 + protein × 4 + fat × 9 + fibre × 2.
class _AddsUp extends StatelessWidget {
  const _AddsUp({required this.ok, required this.parts, required this.kcal});

  final bool ok;
  final int parts;
  final int kcal;

  @override
  Widget build(BuildContext context) {
    return Container(
      key: Key(ok ? 'adds-up' : 'does-not-add-up'),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: ok ? const Color(0xFFE3F1E7) : Palette.amberSoft,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(ok ? Icons.check : Icons.error_outline,
              color: ok ? const Color(0xFF1E6B3E) : Palette.amberInk, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              S.fill(ok ? S.addsUp : S.doesNotAddUp, {'parts': parts, 'kcal': kcal}),
              style: TextStyle(fontSize: 14, color: ok ? const Color(0xFF1E4D30) : Palette.amberInk),
            ),
          ),
        ],
      ),
    );
  }
}
