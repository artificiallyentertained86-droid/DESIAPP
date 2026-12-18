// The app's models read real API responses (fixtures exported by the backend tests).
import 'package:desiplate/api/models.dart';
import 'package:flutter_test/flutter_test.dart';

import 'helpers.dart';

void main() {
  setUpAll(loadStrings);

  test('profile, targets and eligibility', () {
    final me = Me.fromJson(fixture('me'));
    expect(me.hasProfile, isTrue);
    expect(me.eligible, isTrue);
    expect(me.targets!.kcalDay, 2633);
    expect(me.targets!.carbsDay, 296);
    expect(me.profile!.usesInsulin, isTrue);
  });

  test('blocked profile has a message and no targets', () {
    final me = Me.fromJson(fixture('me_blocked'));
    expect(me.eligible, isFalse);
    expect(me.eligibilityReason, 'pregnant');
    expect(me.eligibilityMessage, contains('ask your doctor'));
    expect(me.targets, isNull);
  });

  test('food search results with portions', () {
    final results = (fixture('food_search')['results'] as List).cast<Map<String, dynamic>>();
    final roti = Food.fromJson(results.first);
    expect(roti.code, 'roti_wheat');
    expect(roti.defaultPortion.unit, 'roti');
    expect(roti.defaultPortion.grams, 40);
    expect(roti.verified, isFalse);
  });

  test('scan draft with a flagged item', () {
    final scan = Scan.fromJson(fixture('scan'));
    expect(scan.status, 'ready');
    expect(scan.items, hasLength(2));
    expect(scan.items[0].portionUnit, 'roti');
    expect(scan.items[0].portionCount, 2);
    expect(scan.items[1].flagged, isTrue);
  });

  test('meal preview: estimate with a range and notes', () {
    final meal = Meal.fromJson(fixture('meal_preview'));
    expect(meal.saved, isFalse);
    expect(meal.id, isNull);
    expect(meal.verdict.isEstimate, isTrue);
    expect(meal.verdict.kcalRange, hasLength(2));
    expect(meal.verdict.noteCodes, containsAll(['estimate', 'insulin', 'footer']));
    expect(meal.verdict.notes.length, meal.verdict.noteCodes.length);
  });

  test('saved red meal with a swap', () {
    final meal = Meal.fromJson(fixture('meal_saved'));
    expect(meal.saved, isTrue);
    expect(meal.verdict.code, 'red');
    expect(meal.verdict.swap, isNotNull);
  });

  test('day and week summaries', () {
    final day = DaySummary.fromJson(fixture('day'));
    expect(day.kcalTarget, 2633);
    expect(day.meals, hasLength(1));
    final week = (fixture('week')['days'] as List)
        .cast<Map<String, dynamic>>()
        .map(DaySummary.fromJson)
        .toList();
    expect(week, hasLength(7));
    expect(week.last.red, 1);
  });
}
