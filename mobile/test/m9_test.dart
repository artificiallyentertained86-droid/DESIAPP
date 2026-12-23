// M9: the new look. Daily / Weekly calories, the bottom bar, nutrition per food on the check
// and result screens, typing in your own food (My foods), and the Progress screen.
import 'package:desiplate/api/models.dart';
import 'package:desiplate/budget.dart';
import 'package:desiplate/screens/confirm_screen.dart';
import 'package:desiplate/screens/my_foods_screen.dart';
import 'package:desiplate/screens/progress_screen.dart';
import 'package:desiplate/screens/result_screen.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'helpers.dart';
import 'screens_test.dart' show showScreen, signedIn, startApp;

DaySummary day(String date, int kcal) => DaySummary.fromJson({
      ...fixture('day'),
      'date': date,
      'kcal': kcal,
      'meals': <dynamic>[],
    });

/// The user's own food as the server returns it after "Save this food".
Map<String, dynamic> myFood() => {
      ...(fixture('foods')['foods'] as List).first as Map<String, dynamic>,
      'code': 'my_abc123',
      'name': 'Canteen kabab roll',
      'name_en': 'Canteen kabab roll',
      'verified': false,
      'is_mine': true,
      'portions': [
        {'unit': 'piece', 'label': 'piece', 'grams': 60, 'is_default': true},
      ],
    };

Future<void> type(WidgetTester tester, String key, String text) async {
  await tester.enterText(find.byKey(Key('my-food-$key')), text);
  await tester.pump();
}

void main() {
  setUpAll(loadStrings);

  group('weekly budget', () {
    test('what is left before today is shared over the days left', () {
      final week = [
        day('2026-12-21', 2250), // Monday
        day('2026-12-22', 2560),
        day('2026-12-23', 1393), // today, Wednesday
        day('2026-12-24', 0),
        day('2026-12-25', 0),
        day('2026-12-26', 0),
        day('2026-12-27', 0), // Sunday
      ];
      final plan = WeekPlan.from(dailyTarget: 2633, week: week, today: '2026-12-23');
      expect(plan.target, 18431);
      expect(plan.eaten, 6203);
      expect(plan.left, 12228);
      expect(plan.daysLeft, 5);
      expect(plan.perDay, 2724);
      expect(plan.todayLeft, 1331);
    });

    test('a big day makes the other days smaller', () {
      final light = WeekPlan.from(
          dailyTarget: 2000, week: [for (var d = 21; d <= 27; d++) day('2026-12-$d', 0)], today: '2026-12-22');
      final heavy = WeekPlan.from(
          dailyTarget: 2000,
          week: [day('2026-12-21', 3500), for (var d = 22; d <= 27; d++) day('2026-12-$d', 0)],
          today: '2026-12-22');
      expect(light.perDay, 2333); // 14000 over the 6 days from Tuesday
      expect(heavy.perDay, 1750); // (14000 - 3500) / 6
    });

    test('the week ends on Sunday', () {
      expect(sundayOf('2026-12-23'), '2026-12-27');
      expect(sundayOf('2026-12-27'), '2026-12-27');
      expect(sundayOf('2026-12-28'), '2027-01-03');
    });
  });

  testWidgets('home: Weekly saves the setting and shows the week', (tester) async {
    final weekly = {
      ...fixture('me'),
      'settings': {...fixture('me')['settings'] as Map<String, dynamic>, 'calorie_period': 'week'},
    };
    final backend = FakeBackend()
      ..on('GET /me', fixture('me'))
      ..on('GET /summary/day', fixture('day'))
      ..on('GET /summary/week', fixture('week'))
      ..on('PUT /me/settings', weekly);
    await startApp(tester, backend, tokens: signedIn);

    expect(find.byKey(const Key('hero')), findsOneWidget);
    expect(find.text(S.kcalLeft), findsOneWidget);
    expect(find.byKey(const Key('week-card')), findsOneWidget);

    await tester.tap(find.byKey(const Key('period-week')));
    await tester.pumpAndSettle();
    expect(backend.callsTo('PUT', '/me/settings').single.body, {'calorie_period': 'week'});
    expect(find.text(S.kcalLeftWeek), findsOneWidget);
    expect(find.text(S.todaysShare), findsOneWidget);
    expect(backend.callsTo('GET', '/summary/week').length, greaterThanOrEqualTo(2));
  });

  testWidgets('bottom bar: Progress and Me open as tabs', (tester) async {
    final backend = FakeBackend()
      ..on('GET /me', fixture('me'))
      ..on('GET /summary/day', fixture('day'))
      ..on('GET /summary/week', fixture('week'))
      ..on('GET /meals', fixture('meals'));
    await startApp(tester, backend, tokens: signedIn);

    await tester.tap(find.byKey(const Key('nav-progress')));
    await tester.pumpAndSettle();
    expect(find.byType(ProgressScreen), findsOneWidget);

    await tester.tap(find.byKey(const Key('nav-me')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('ramadan-switch')), findsOneWidget);
    expect(find.byKey(const Key('open-my-foods')), findsOneWidget);
  });

  testWidgets('check screen: calories, carbs, protein and fat for each food and the meal',
      (tester) async {
    final scan = Scan.fromJson(fixture('scan'));
    await showScreen(tester, FakeBackend(), ConfirmScreen(mealType: 'lunch', scan: scan, photo: tinyPng));

    expect(find.byKey(const Key('meal-total')), findsOneWidget);
    expect(find.byKey(const Key('macros-0')), findsOneWidget);
    expect(find.byKey(const Key('macros-1')), findsOneWidget);

    // Two roti: the meal total follows the stepper.
    final roti = scan.items[0].food;
    String totalKcal() => tester
        .widgetList<Text>(find.descendant(of: find.byKey(const Key('meal-total')), matching: find.byType(Text)))
        .map((t) => t.data ?? '')
        .firstWhere((t) => t.endsWith(' kcal'));
    final before = totalKcal();
    await tester.tap(find.byKey(const Key('plus-0')));
    await tester.pump();
    expect(totalKcal(), isNot(before));
    expect(roti.proteinPer100, greaterThan(0));
  });

  testWidgets('not recognised: type the food and its values, then it is used', (tester) async {
    final json = fixture('scan');
    final items = (json['items'] as List).cast<Map<String, dynamic>>();
    items[1] = {...items[1], 'is_unknown': true, 'flagged': true};
    final scan = Scan.fromJson(json);
    final backend = FakeBackend()
      ..on('POST /me/foods', myFood(), status: 201)
      ..on('POST /scans/${scan.id}/confirm', fixture('meal_preview'));
    await showScreen(tester, backend, ConfirmScreen(mealType: 'lunch', scan: scan, photo: tinyPng));

    await tester.tap(find.byKey(const Key('type-1')));
    await tester.pumpAndSettle();
    await type(tester, 'name', 'Canteen kabab roll');
    await type(tester, 'serving', 'piece');
    await type(tester, 'grams', '60');
    await type(tester, 'kcal', '150');
    await type(tester, 'carbs', '6');
    await type(tester, 'protein', '9');
    await type(tester, 'fat', '10');
    expect(find.byKey(const Key('adds-up')), findsOneWidget);

    await tester.tap(find.byKey(const Key('my-food-save')));
    await tester.pumpAndSettle();
    final sent = backend.callsTo('POST', '/me/foods').single.body as Map<String, dynamic>;
    expect(sent['name'], 'Canteen kabab roll');
    expect(sent['serving_name'], 'piece');
    expect(sent['grams'], 60);
    expect(sent['kcal'], 150);
    expect(sent['category'], scan.items[1].food.category); // the scan's guess of the group
    expect(sent['share_with_dietitian'], isTrue);

    expect(find.text('Canteen kabab roll'), findsOneWidget);
    expect(find.byKey(const Key('type-1')), findsNothing); // no longer "not sure"
    await tester.tap(find.byKey(const Key('get-result')));
    await tester.pumpAndSettle();
    final confirm = backend.callsTo('POST', '/scans/${scan.id}/confirm').first.body as Map;
    expect((confirm['items'] as List)[1]['food_code'], 'my_abc123');
  });

  testWidgets('numbers that do not add up are pointed out', (tester) async {
    final json = fixture('scan');
    final items = (json['items'] as List).cast<Map<String, dynamic>>();
    items[1] = {...items[1], 'is_unknown': true};
    await showScreen(tester, FakeBackend(), ConfirmScreen(mealType: 'lunch', scan: Scan.fromJson(json)));
    await tester.tap(find.byKey(const Key('type-1')));
    await tester.pumpAndSettle();
    await type(tester, 'kcal', '400');
    await type(tester, 'carbs', '6');
    await type(tester, 'protein', '9');
    await type(tester, 'fat', '10');
    expect(find.byKey(const Key('does-not-add-up')), findsOneWidget);
  });

  testWidgets('result: total calories, carbs, protein, fat and each food', (tester) async {
    final meal = Meal.fromJson(fixture('meal_preview'));
    await showScreen(tester, FakeBackend(), ResultScreen(meal: meal, onSave: () async => meal));

    expect(find.byKey(const Key('total-kcal')), findsOneWidget);
    expect(find.byKey(const Key('macros')), findsOneWidget);
    expect(find.byKey(const Key('food-table')), findsOneWidget);
    expect(find.text(S.carbsProteinFat), findsOneWidget);
    for (final item in meal.items) {
      expect(find.text(item.name), findsWidgets);
    }
    expect(meal.protein, greaterThan(0));
    expect(meal.items.first.protein, greaterThan(0));
  });

  testWidgets('progress: summary, carbs per day, the meal mix and the meal to watch', (tester) async {
    final today = isoDate(DateTime.now());
    final meals = fixture('meals');
    for (final m in (meals['meals'] as List).cast<Map<String, dynamic>>()) {
      m['logged_on'] = today;
    }
    final backend = FakeBackend()..on('GET /meals', meals);
    await showScreen(tester, backend, const ProgressScreen());

    expect(find.byKey(const Key('progress-summary')), findsOneWidget);
    expect(find.byKey(const Key('carbs-chart')), findsOneWidget);
    expect(find.byKey(const Key('verdict-mix')), findsOneWidget);
    expect(find.byKey(const Key('meal-to-watch')), findsOneWidget); // the fixture meal is red

    await tester.tap(find.byKey(const Key('range-month')));
    await tester.pumpAndSettle();
    expect(backend.callsTo('GET', '/meals'), hasLength(2));
  });

  testWidgets('My foods: listed, and removing one asks first', (tester) async {
    final backend = FakeBackend()
      ..on('GET /me/foods', {
        'foods': [myFood()],
      })
      ..on('DELETE /me/foods/my_abc123', null, status: 204);
    await showScreen(tester, backend, const MyFoodsScreen());

    expect(find.byKey(const Key('my-food-my_abc123')), findsOneWidget);
    await tester.tap(find.byKey(const Key('remove-my-food-my_abc123')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('confirm-remove-food')));
    await tester.pumpAndSettle();
    expect(backend.callsTo('DELETE', '/me/foods/my_abc123'), hasLength(1));
  });
}
