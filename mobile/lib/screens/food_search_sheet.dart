import 'dart:async';

import 'package:flutter/material.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
import 'messages.dart';
import 'my_food_sheet.dart';

/// Opens food search in a bottom sheet; returns the chosen food or null.
Future<Food?> showFoodSearch(BuildContext context) {
  return showModalBottomSheet<Food>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (_) => const FractionallySizedBox(heightFactor: 0.9, child: FoodSearch()),
  );
}

/// Search in English, Urdu or Roman Urdu: "chawal", "چاول" and "rice" all work (section 10).
class FoodSearch extends StatefulWidget {
  const FoodSearch({super.key});

  @override
  State<FoodSearch> createState() => _FoodSearchState();
}

class _FoodSearchState extends State<FoodSearch> {
  final _query = TextEditingController();
  Timer? _debounce;
  List<Food> _results = const [];
  bool _busy = false;
  String? _error;
  bool _offline = false; // results come from the phone's copy of the food table
  int _searchId = 0;

  @override
  void dispose() {
    _debounce?.cancel();
    _query.dispose();
    super.dispose();
  }

  void _changed(String text) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), () => _search(text.trim()));
  }

  Future<void> _search(String text) async {
    if (text.isEmpty) {
      setState(() => _results = const []);
      return;
    }
    final state = AppScope.read(context).notifier!;
    final id = ++_searchId;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final foods = await state.api.searchFoods(text, state.language);
      if (mounted && id == _searchId) {
        setState(() {
          _results = foods;
          _offline = false;
        });
      }
    } on ApiException catch (e) {
      if (!mounted || id != _searchId) return;
      if (e.isNetwork && !state.foodCache.isEmpty) {
        setState(() {
          _results = state.foodCache.search(text);
          _offline = true;
        });
      } else {
        setState(() => _error = errorText(e));
      }
    } catch (e) {
      if (mounted && id == _searchId) setState(() => _error = errorText(e));
    } finally {
      if (mounted && id == _searchId) setState(() => _busy = false);
    }
  }

  Future<void> _typeOwn() async {
    final navigator = Navigator.of(context);
    final food = await showMyFoodSheet(context, name: _query.text.trim());
    if (food != null) navigator.pop(food);
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 16,
        right: 16,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom,
      ),
      child: Column(
        children: [
          TextField(
            key: const Key('food-search'),
            controller: _query,
            autofocus: true,
            decoration: InputDecoration(
              labelText: S.searchFoods,
              hintText: S.searchHint,
              prefixIcon: Icon(Icons.search),
            ),
            onChanged: _changed,
          ),
          if (_busy) const LinearProgressIndicator(),
          if (_offline)
            Padding(
              key: const Key('offline-search'),
              padding: const EdgeInsets.all(8),
              child: Row(children: [
                const Icon(Icons.cloud_off, size: 18),
                const SizedBox(width: 8),
                Expanded(child: Text(S.offlineSearch)),
              ]),
            ),
          if (_error != null) Padding(padding: const EdgeInsets.all(8), child: Text(_error!)),
          if (!_busy && _error == null && _query.text.trim().isNotEmpty && _results.isEmpty)
            Padding(padding: EdgeInsets.all(16), child: Text(S.noFoodsFound)),
          // Not in the list: type it in with its own values (D9.1).
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton.icon(
              key: const Key('type-own-food'),
              icon: const Icon(Icons.edit_note),
              label: Text(S.typeOwnFood),
              onPressed: _typeOwn,
            ),
          ),
          Expanded(
            child: ListView.builder(
              itemCount: _results.length,
              itemBuilder: (context, i) {
                final food = _results[i];
                return ListTile(
                  key: Key('result-${food.code}'),
                  title: Text(food.name),
                  subtitle: Text('${food.defaultPortion.label} · '
                      '${(food.kcalPer100 * food.defaultPortion.grams / 100).round()} kcal'),
                  trailing: food.isMine
                      ? Chip(label: Text(S.myFoodTag))
                      : food.verified
                          ? null
                          : Chip(label: Text(S.estimated)),
                  onTap: () => Navigator.of(context).pop(food),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}
