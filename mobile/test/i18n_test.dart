import 'package:desiplate/api/models.dart';
import 'package:desiplate/app.dart';
import 'package:desiplate/app_state.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'helpers.dart';

void main() {
  setUpAll(loadStrings);
  tearDown(() => S.setLanguage('en'));

  test('every key exists in English, Urdu and Roman Urdu, and none is empty', () {
    final tables = readStringTables();
    final keys = tables['en']!.keys.toSet();
    for (final lang in S.languages) {
      expect(tables[lang]!.keys.toSet(), keys, reason: '$lang has different keys');
      for (final entry in tables[lang]!.entries) {
        expect(entry.value.trim(), isNotEmpty, reason: '$lang ${entry.key}');
        // Placeholders such as {n} survive translation.
        final holes = RegExp(r'\{\w+\}').allMatches(tables['en']![entry.key]!).map((m) => m[0]);
        for (final hole in holes) {
          expect(entry.value, contains(hole), reason: '$lang ${entry.key} lost $hole');
        }
      }
    }
  });

  test('every meal type has a name in every language', () {
    for (final lang in S.languages) {
      S.setLanguage(lang);
      for (final code in ['breakfast', 'lunch', 'dinner', 'snack', 'suhoor', 'iftar', 'night_snack']) {
        expect(S.mealType(code), isNot('meal_$code'), reason: '$lang $code');
      }
    }
  });

  test('a missing key falls back to English, then to the key itself', () {
    final tables = readStringTables();
    S.useTables({...tables, 'ur': {...tables['ur']!}..remove('saved')});
    S.setLanguage('ur');
    expect(S.saved, tables['en']!['saved']);
    expect(S.t('no_such_key'), 'no_such_key');
    expect(S.signIn, tables['ur']!['signIn']);
    S.useTables(tables);
  });

  test('fill puts numbers into placeholders', () {
    expect(S.fill('{n} meals', {'n': 3}), '3 meals');
  });

  test('an unknown language means English', () {
    S.setLanguage('fr');
    expect(S.language, 'en');
  });

  testWidgets('Urdu turns the whole app right to left; Roman Urdu stays left to right',
      (tester) async {
    useTallScreen(tester);
    final backend = FakeBackend()
      ..on('GET /summary/day', fixture('day'))
      ..on('GET /foods', null, status: 404);
    final state = AppState(backend.api(tokens: null));
    final me = fixture('me');

    Future<void> showIn(String lang) async {
      state.setMe(Me.fromJson({
        ...me,
        'user': {...me['user'] as Map<String, dynamic>, 'language': lang},
      }));
      await tester.pumpWidget(DesiPlateApp(state: state, photos: FakePhotos()));
      await tester.pumpAndSettle();
    }

    await showIn('ur');
    final tables = readStringTables();
    expect(find.text(tables['ur']!['scanMeal']!), findsOneWidget);
    expect(Directionality.of(tester.element(find.byKey(const Key('scan-meal')))), TextDirection.rtl);

    await showIn('ur_roman');
    expect(find.text(tables['ur_roman']!['scanMeal']!), findsOneWidget);
    expect(Directionality.of(tester.element(find.byKey(const Key('scan-meal')))), TextDirection.ltr);
  });
}
