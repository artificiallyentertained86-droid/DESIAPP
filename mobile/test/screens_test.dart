import 'package:desiplate/api/models.dart';
import 'package:desiplate/api/token_store.dart';
import 'package:desiplate/app.dart';
import 'package:desiplate/app_state.dart';
import 'package:desiplate/screens/confirm_screen.dart';
import 'package:desiplate/screens/diary_screen.dart';
import 'package:desiplate/screens/result_screen.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'helpers.dart';

const signedIn = Tokens(access: 'a', refresh: 'r');

/// The whole app, started with the given backend.
Future<AppState> startApp(WidgetTester tester, FakeBackend backend, {Tokens? tokens}) async {
  useTallScreen(tester);
  final state = AppState(backend.api(tokens: tokens));
  await tester.pumpWidget(DesiPlateApp(state: state, photos: FakePhotos()));
  await state.start();
  await tester.pumpAndSettle();
  return state;
}

/// One screen inside the app scope, with a signed-in API.
Future<AppState> showScreen(WidgetTester tester, FakeBackend backend, Widget screen) async {
  useTallScreen(tester);
  final api = backend.api(tokens: signedIn);
  await api.loadTokens();
  final state = AppState(api)..setMe(Me.fromJson(fixture('me')));
  await tester.pumpWidget(AppScope(
    state: state,
    photos: FakePhotos(),
    child: MaterialApp(home: screen),
  ));
  await tester.pumpAndSettle();
  return state;
}

void main() {
  setUpAll(loadStrings);

  testWidgets('welcome: a code can be sent only after consent and an email', (tester) async {
    final backend = FakeBackend()..on('POST /auth/otp/request', null, status: 204);
    await startApp(tester, backend);

    FilledButton sendButton() => tester.widget<FilledButton>(find.byKey(const Key('send-code')));
    expect(find.text(S.welcomeTitle), findsOneWidget);
    expect(find.text(S.notMedicalAdvice), findsOneWidget);
    expect(sendButton().onPressed, isNull);

    await tester.enterText(find.byKey(const Key('email')), 'ayesha@example.com');
    await tester.pump();
    expect(sendButton().onPressed, isNull); // still no consent

    await tester.tap(find.byKey(const Key('consent')));
    await tester.pump();
    expect(sendButton().onPressed, isNotNull);

    await tester.tap(find.byKey(const Key('send-code')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('code')), findsOneWidget);
    expect(backend.callsTo('POST', '/auth/otp/request').single.body, {'email': 'ayesha@example.com'});
  });

  testWidgets('home: calories left, bars and today\'s meals', (tester) async {
    final backend = FakeBackend()
      ..on('GET /me', fixture('me'))
      ..on('GET /summary/day', fixture('day'));
    await startApp(tester, backend, tokens: signedIn);

    final day = fixture('day');
    final left = (day['kcal_target'] as int) - (day['kcal'] as num).round();
    expect(find.byKey(const Key('kcal-left')), findsOneWidget);
    expect(find.text('$left'), findsOneWidget);
    expect(find.text(S.kcalLeft), findsOneWidget);
    expect(find.text(S.mealType('snack')), findsOneWidget);
    expect(find.byKey(const Key('scan-meal')), findsOneWidget);
  });

  testWidgets('home: blocked profile shows the doctor message', (tester) async {
    final backend = FakeBackend()
      ..on('GET /me', fixture('me_blocked'))
      ..on('GET /summary/day', {...fixture('day'), 'kcal_target': null, 'carbs_target': null,
            'sugar_target': null, 'kcal_left': null, 'carbs_left': null});  // dart format off
    await startApp(tester, backend, tokens: signedIn);
    expect(find.byKey(const Key('not-eligible')), findsOneWidget);
    expect(find.byKey(const Key('kcal-left')), findsNothing);
  });

  testWidgets('confirm: steppers change portions, then the preview is asked for', (tester) async {
    final scan = Scan.fromJson(fixture('scan'));
    final backend = FakeBackend()..on('POST /scans/${scan.id}/confirm', fixture('meal_preview'));
    await showScreen(tester, backend, ConfirmScreen(mealType: 'lunch', scan: scan, photo: tinyPng));

    expect(find.byKey(const Key('check-1')), findsOneWidget); // flagged karahi
    expect(find.byKey(const Key('check-0')), findsNothing);
    expect(find.text('2 roti (80 g)'), findsOneWidget);

    await tester.tap(find.byKey(const Key('plus-0')));
    await tester.pump();
    expect(find.text('2.5 roti (100 g)'), findsOneWidget);

    await tester.tap(find.byKey(const Key('unit-1-grams')));
    await tester.pump();
    expect(find.text('180 g'), findsOneWidget);
    await tester.tap(find.byKey(const Key('minus-1')));
    await tester.pump();
    expect(find.text('170 g'), findsOneWidget);

    await tester.tap(find.byKey(const Key('get-result')));
    await tester.pumpAndSettle();

    final sent = backend.callsTo('POST', '/scans/${scan.id}/confirm').single.body as Map;
    expect(sent['save'], isFalse);
    final items = (sent['items'] as List).cast<Map>();
    expect(items[0]['portion_unit'], 'roti');
    expect(items[0]['portion_count'], 2.5);
    expect(items[0]['scan_item_id'], scan.items[0].id);
    expect(items[1]['grams'], 170);
    expect(items[1]['fat_level'], 'high');
    expect(find.byType(ResultScreen), findsOneWidget);
  });

  testWidgets('confirm: a removed food is not sent', (tester) async {
    final scan = Scan.fromJson(fixture('scan'));
    final backend = FakeBackend()..on('POST /scans/${scan.id}/confirm', fixture('meal_preview'));
    await showScreen(tester, backend, ConfirmScreen(mealType: 'lunch', scan: scan));
    await tester.tap(find.byKey(const Key('remove-1')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('get-result')));
    await tester.pumpAndSettle();
    final sent = backend.calls.single.body as Map;
    expect((sent['items'] as List), hasLength(1));
  });

  testWidgets('result: badge with words, range, notes, footer, then save', (tester) async {
    final meal = Meal.fromJson(fixture('meal_preview'));
    var saves = 0;
    final state = await showScreen(
      tester,
      FakeBackend(),
      ResultScreen(meal: meal, onSave: () async {
        saves++;
        return meal;
      }),
    );
    final before = state.mealsVersion;

    expect(find.byKey(const Key('verdict-green')), findsOneWidget);
    expect(find.text(meal.verdict.label), findsOneWidget);
    final range = meal.verdict.kcalRange!;
    expect(find.text('${S.about} ${range[0]} – ${range[1]} kcal'), findsOneWidget);
    expect(find.byKey(const Key('note-estimate')), findsOneWidget);
    expect(find.byKey(const Key('note-insulin')), findsOneWidget);
    expect(find.byKey(const Key('footer')), findsOneWidget);
    expect(find.byKey(const Key('swap')), findsNothing); // green: no swap

    await tester.tap(find.byKey(const Key('save')));
    await tester.pumpAndSettle();
    expect(saves, 1);
    expect(state.mealsVersion, before + 1);
    expect(find.text(S.saved), findsOneWidget);
  });

  testWidgets('result: red meal shows its swap', (tester) async {
    final meal = Meal.fromJson(fixture('meal_saved'));
    await showScreen(tester, FakeBackend(), ResultScreen(meal: meal, onSave: () async => meal));
    expect(find.byKey(const Key('verdict-red')), findsOneWidget);
    expect(find.byKey(const Key('swap')), findsOneWidget);
    expect(find.text(meal.verdict.swap!), findsOneWidget);
    expect(find.byKey(const Key('reason')), findsWidgets);
  });

  testWidgets('diary: week strip and removing a meal', (tester) async {
    final meals = fixture('meals');
    final meal = (meals['meals'] as List).first as Map<String, dynamic>;
    final backend = FakeBackend()
      ..on('GET /summary/week', fixture('week'))
      ..on('GET /meals', meals)
      ..on('DELETE /meals/${meal['id']}', null, status: 204);
    await showScreen(tester, backend, const DiaryScreen());

    expect(find.byKey(Key('meal-${meal['id']}')), findsOneWidget);
    expect(find.byKey(Key('week-${fixture('week')['end_date']}')), findsOneWidget);

    await tester.tap(find.byKey(Key('delete-${meal['id']}')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('confirm-delete')));
    await tester.pumpAndSettle();
    expect(backend.callsTo('DELETE', '/meals/${meal['id']}'), hasLength(1));
    expect(backend.callsTo('GET', '/meals'), hasLength(2)); // reloaded
  });
}
