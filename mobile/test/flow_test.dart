// M5 "done when": first launch to a saved meal. This walks the whole path with a fake backend;
// the 3-minute target itself is timed by a person on a real phone (README, M5 tester script).
import 'package:desiplate/app.dart';
import 'package:desiplate/app_state.dart';
import 'package:desiplate/screens/confirm_screen.dart';
import 'package:desiplate/screens/home_screen.dart';
import 'package:desiplate/screens/result_screen.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'helpers.dart';

void main() {
  setUpAll(loadStrings);

  testWidgets('first launch to saved meal', (tester) async {
    useTallScreen(tester);
    final scan = fixture('scan');
    final backend = FakeBackend()
      ..on('POST /auth/otp/request', null, status: 204)
      ..on('POST /auth/otp/verify', fixture('tokens'))
      ..on('GET /me', meWithoutProfile())
      ..on('PUT /me/profile', fixture('me'))
      ..on('GET /summary/day', fixture('day'))
      ..on('POST /scans', scan)
      ..on('POST /scans/${scan['id']}/confirm', fixture('meal_preview'));
    final photos = FakePhotos();
    final state = AppState(backend.api());
    await tester.pumpWidget(DesiPlateApp(state: state, photos: photos));
    await state.start();
    await tester.pumpAndSettle();

    Future<void> tap(String key) async {
      await tester.tap(find.byKey(Key(key)));
      await tester.pumpAndSettle();
    }

    Future<void> type(String key, String text) async {
      await tester.enterText(find.byKey(Key(key)), text);
      await tester.pumpAndSettle();
    }

    // Screen 1: consent, email, code.
    await tap('consent');
    await type('email', 'ayesha@example.com');
    await tap('send-code');
    await type('code', '123456');
    await tap('sign-in');

    // Screen 2: four steps, then targets.
    await type('birth-year', '1984');
    await tap('choice-male');
    await tap('next-0');
    await type('height', '175');
    await type('weight', '80');
    await tap('next-1');
    await tap('choice-moderate');
    await tap('next-2');
    await tap('choice-type2');
    await tap('choice-maintain');
    await tap('next-3');
    expect(find.byKey(const Key('target-kcal')), findsOneWidget);
    expect(find.text('2633'), findsOneWidget);
    final profile = backend.callsTo('PUT', '/me/profile').single.body as Map;
    expect(profile['birth_year'], 1984);
    expect(profile['activity_level'], 'moderate');
    await tap('start');

    // Screen 3 to 6: home, camera, confirm, result.
    expect(find.byType(HomeScreen), findsOneWidget);
    await tap('scan-meal');
    await tap('take-photo');
    expect(photos.taken, 1);
    expect(find.byType(ConfirmScreen), findsOneWidget);
    await tap('get-result');
    expect(find.byType(ResultScreen), findsOneWidget);
    await tap('save');

    // Back home, saved.
    expect(find.byType(HomeScreen), findsOneWidget);
    expect(find.text(S.saved), findsOneWidget);
    final confirms = backend.callsTo('POST', '/scans/${scan['id']}/confirm');
    expect(confirms.map((c) => (c.body as Map)['save']).toList(), [false, true]);
    expect(backend.callsTo('GET', '/summary/day').length, greaterThanOrEqualTo(2));
  });
}
