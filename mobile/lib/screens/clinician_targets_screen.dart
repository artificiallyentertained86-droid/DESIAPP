import 'package:flutter/material.dart';

import '../app.dart';
import '../strings.dart';
import 'messages.dart';

/// Numbers from the user's doctor or dietitian. Each replaces only its own target (section 7).
class ClinicianTargetsScreen extends StatefulWidget {
  const ClinicianTargetsScreen({super.key});

  @override
  State<ClinicianTargetsScreen> createState() => _ClinicianTargetsScreenState();
}

class _ClinicianTargetsScreenState extends State<ClinicianTargetsScreen> {
  final _fields = {
    'kcal_day': TextEditingController(),
    'carbs_g_day': TextEditingController(),
    'sugar_g_day': TextEditingController(),
    'carbs_g_meal_max': TextEditingController(),
  };
  Map<String, String> get _labels => {
    'kcal_day': S.kcalDay,
    'carbs_g_day': S.carbsDay,
    'sugar_g_day': S.sugarDay,
    'carbs_g_meal_max': S.carbsMealMax,
  };
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    for (final c in _fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final values = <String, num>{};
    for (final entry in _fields.entries) {
      final text = entry.value.text.trim();
      if (text.isEmpty) continue;
      final number = num.tryParse(text);
      if (number == null) {
        setState(() => _error = S.checkValues);
        return;
      }
      values[entry.key] = number;
    }
    if (values.isEmpty) {
      Navigator.of(context).pop();
      return;
    }
    final api = AppScope.read(context).notifier!.api;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final me = await api.saveClinicianTargets(values);
      if (mounted) Navigator.of(context).pop(me);
    } catch (e) {
      if (mounted) setState(() => _error = errorText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(S.clinicianTitle)),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          Text(S.clinicianHelp),
          const SizedBox(height: 16),
          for (final entry in _fields.entries) ...[
            TextField(
              key: Key('clinician-${entry.key}'),
              controller: entry.value,
              keyboardType: TextInputType.number,
              decoration: InputDecoration(labelText: _labels[entry.key]),
            ),
            const SizedBox(height: 12),
          ],
          if (_error != null)
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          const SizedBox(height: 12),
          FilledButton(onPressed: _busy ? null : _save, child: Text(S.save)),
          if (_busy) const LinearProgressIndicator(),
        ],
      ),
    );
  }
}
