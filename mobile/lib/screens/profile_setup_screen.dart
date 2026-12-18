import 'package:flutter/material.dart';

import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
import 'clinician_targets_screen.dart';
import 'messages.dart';

/// Screen 2: four short steps, then the calculated daily targets (section 9).
class ProfileSetupScreen extends StatefulWidget {
  const ProfileSetupScreen({super.key, required this.onDone, this.initial});

  /// Called with the saved profile when the user taps Start.
  final void Function(Me me) onDone;
  final Profile? initial;

  @override
  State<ProfileSetupScreen> createState() => _ProfileSetupScreenState();
}

class _ProfileSetupScreenState extends State<ProfileSetupScreen> {
  late final TextEditingController _birthYear;
  late final TextEditingController _height;
  late final TextEditingController _weight;
  String? _sex;
  bool _pregnant = false;
  String? _activity;
  String? _diabetes;
  String? _goal;
  bool _insulin = false;
  int _step = 0;
  bool _busy = false;
  String? _error;
  Me? _saved;

  @override
  void initState() {
    super.initState();
    final p = widget.initial;
    _birthYear = TextEditingController(text: p?.birthYear.toString() ?? '');
    _height = TextEditingController(text: p == null ? '' : gramsText(p.heightCm));
    _weight = TextEditingController(text: p == null ? '' : gramsText(p.weightKg));
    _sex = p?.sex;
    _pregnant = p?.isPregnant ?? false;
    _activity = p?.activityLevel;
    _diabetes = p?.diabetesType;
    _goal = p?.goal;
    _insulin = p?.usesInsulin ?? false;
  }

  @override
  void dispose() {
    _birthYear.dispose();
    _height.dispose();
    _weight.dispose();
    super.dispose();
  }

  bool _stepValid(int step) {
    final year = int.tryParse(_birthYear.text);
    final height = double.tryParse(_height.text);
    final weight = double.tryParse(_weight.text);
    return switch (step) {
      0 => year != null && year >= 1900 && year <= DateTime.now().year && _sex != null,
      1 => height != null && height >= 50 && height <= 250 && weight != null && weight >= 20 && weight <= 350,
      2 => _activity != null,
      _ => _diabetes != null && _goal != null,
    };
  }

  Future<void> _save() async {
    final state = AppScope.read(context).notifier!;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final me = await state.api.saveProfile(
        Profile(
          birthYear: int.parse(_birthYear.text),
          sex: _sex!,
          heightCm: double.parse(_height.text),
          weightKg: double.parse(_weight.text),
          activityLevel: _activity!,
          diabetesType: _diabetes!,
          goal: _goal!,
          usesInsulin: _insulin,
          isPregnant: _sex == 'female' && _pregnant,
        ),
        language: state.language,
      );
      if (mounted) setState(() => _saved = me);
    } catch (e) {
      if (mounted) setState(() => _error = errorText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _continue() {
    if (!_stepValid(_step)) {
      setState(() => _error = S.checkValues);
      return;
    }
    setState(() => _error = null);
    if (_step < 3) {
      setState(() => _step++);
    } else {
      _save();
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_saved != null) {
      return _TargetsSummary(
        me: _saved!,
        onChanged: (me) => setState(() => _saved = me),
        onStart: () => widget.onDone(_saved!),
      );
    }
    return Scaffold(
      appBar: AppBar(title: Text(S.profileTitle)),
      body: Stepper(
        key: const Key('profile-stepper'),
        currentStep: _step,
        onStepContinue: _busy ? null : _continue,
        onStepCancel: _step == 0 ? null : () => setState(() => _step--),
        onStepTapped: (i) => setState(() => _step = i < _step ? i : _step),
        controlsBuilder: (context, details) => Padding(
          padding: const EdgeInsets.only(top: 16),
          child: Row(
            children: [
              FilledButton(
                key: Key('next-${details.stepIndex}'),
                onPressed: details.onStepContinue,
                child: Text(details.stepIndex < 3 ? S.next : S.save),
              ),
              const SizedBox(width: 8),
              if (details.stepIndex > 0)
                TextButton(onPressed: details.onStepCancel, child: Text(S.back)),
            ],
          ),
        ),
        steps: [
          Step(
            title: Text(S.stepAgeSex),
            isActive: _step >= 0,
            content: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TextField(
                  key: const Key('birth-year'),
                  controller: _birthYear,
                  keyboardType: TextInputType.number,
                  maxLength: 4,
                  decoration: InputDecoration(labelText: S.birthYear),
                ),
                Wrap(
                  spacing: 8,
                  children: [
                    _choice('male', S.male, _sex, (v) => setState(() => _sex = v)),
                    _choice('female', S.female, _sex, (v) => setState(() => _sex = v)),
                  ],
                ),
                if (_sex == 'female')
                  SwitchListTile(
                    key: const Key('pregnant'),
                    title: Text(S.pregnant),
                    value: _pregnant,
                    onChanged: (v) => setState(() => _pregnant = v),
                    contentPadding: EdgeInsets.zero,
                  ),
              ],
            ),
          ),
          Step(
            title: Text(S.stepBody),
            isActive: _step >= 1,
            content: Column(
              children: [
                TextField(
                  key: const Key('height'),
                  controller: _height,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: S.heightCm),
                ),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('weight'),
                  controller: _weight,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: S.weightKg),
                ),
              ],
            ),
          ),
          Step(
            title: Text(S.stepActivity),
            isActive: _step >= 2,
            content: Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final (value, label) in [
                  ('sedentary', S.activitySedentary),
                  ('light', S.activityLight),
                  ('moderate', S.activityModerate),
                  ('active', S.activityActive),
                ])
                  _choice(value, label, _activity, (v) => setState(() => _activity = v)),
              ],
            ),
          ),
          Step(
            title: Text(S.stepDiabetes),
            isActive: _step >= 3,
            content: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final (value, label) in [
                      ('type1', S.diabetesType1),
                      ('type2', S.diabetesType2),
                      ('prediabetes', S.diabetesPre),
                      ('gestational', S.diabetesGestational),
                      ('other', S.diabetesOther),
                    ])
                      if (value != 'gestational' || _sex == 'female')
                        _choice(value, label, _diabetes, (v) => setState(() => _diabetes = v)),
                  ],
                ),
                SwitchListTile(
                  key: const Key('insulin'),
                  title: Text(S.usesInsulin),
                  value: _insulin,
                  onChanged: (v) => setState(() => _insulin = v),
                  contentPadding: EdgeInsets.zero,
                ),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final (value, label) in [
                      ('lose', S.goalLose),
                      ('maintain', S.goalMaintain),
                      ('gain', S.goalGain),
                    ])
                      _choice(value, label, _goal, (v) => setState(() => _goal = v)),
                  ],
                ),
                if (_busy) const LinearProgressIndicator(),
              ],
            ),
          ),
        ],
      ),
      bottomNavigationBar: _error == null
          ? null
          : Padding(
              padding: const EdgeInsets.all(16),
              child: Text(
                _error!,
                key: const Key('error'),
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ),
    );
  }

  Widget _choice(String value, String label, String? current, void Function(String) onPick) {
    return ChoiceChip(
      key: Key('choice-$value'),
      label: Text(label),
      selected: current == value,
      onSelected: (_) => onPick(value),
    );
  }
}

/// The end of setup: daily targets, or the "not set up for you yet" message (section 11).
class _TargetsSummary extends StatelessWidget {
  const _TargetsSummary({required this.me, required this.onChanged, required this.onStart});

  final Me me;
  final void Function(Me me) onChanged;
  final VoidCallback onStart;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final t = me.targets;
    return Scaffold(
      appBar: AppBar(title: Text(S.yourDailyTargets)),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          if (!me.eligible)
            Card(
              key: const Key('not-eligible'),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Text(me.eligibilityMessage ?? '', style: theme.textTheme.titleMedium),
              ),
            ),
          if (t != null) ...[
            _Big(key: const Key('target-kcal'), value: '${t.kcalDay}', label: S.kcalPerDay),
            _Big(value: '${t.carbsDay}', label: S.carbsPerDay),
            _Big(value: '${t.sugarDay}', label: S.sugarPerDay),
            for (final warning in me.warnings)
              Card(
                color: theme.colorScheme.tertiaryContainer,
                child: Padding(padding: const EdgeInsets.all(16), child: Text(warning)),
              ),
            TextButton(
              key: const Key('clinician'),
              onPressed: () async {
                final updated = await Navigator.of(context).push<Me>(
                  MaterialPageRoute(builder: (_) => const ClinicianTargetsScreen()),
                );
                if (updated != null) onChanged(updated);
              },
              child: Text(S.editWithClinician),
            ),
          ],
          const SizedBox(height: 24),
          FilledButton(key: const Key('start'), onPressed: onStart, child: Text(S.start)),
        ],
      ),
    );
  }
}

class _Big extends StatelessWidget {
  const _Big({super.key, required this.value, required this.label});

  final String value;
  final String label;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.baseline,
        textBaseline: TextBaseline.alphabetic,
        children: [
          Text(value, style: theme.textTheme.displaySmall),
          const SizedBox(width: 8),
          Expanded(child: Text(label, style: theme.textTheme.titleMedium)),
        ],
      ),
    );
  }
}
