import 'dart:convert';

import 'package:desiplate/api/token_store.dart';
import 'package:desiplate/app.dart';
import 'package:desiplate/app_state.dart';
import 'package:desiplate/offline/offline_queue.dart';
import 'package:desiplate/screens/confirm_screen.dart';
import 'package:desiplate/storage/local_files.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import 'helpers.dart';

const signedIn = Tokens(access: 'a', refresh: 'r');

http.Response networkDown(Call _) => throw http.ClientException('offline');

Map<String, dynamic> meWith({bool ramadanMode = false, bool promptDue = false}) => {
      ...fixture('me'),
      'settings': {
        'ramadan_mode': ramadanMode,
        'is_ramadan': ramadanMode || promptDue,
        'ramadan_prompt_due': promptDue,
        'hijri_date': '1448-09-02',
      },
    };

/// The whole app, signed in, with the given backend and phone storage.
Future<AppState> startApp(WidgetTester tester, FakeBackend backend, {LocalFiles? files}) async {
  useTallScreen(tester);
  backend.routes.putIfAbsent('GET /summary/day', () => (_) => FakeBackend.json(fixture('day')));
  backend.routes.putIfAbsent(
      'GET /foods', () => (_) => FakeBackend.json(fixture('foods')));
  final state = AppState(backend.api(tokens: signedIn), files: files ?? MemoryFiles());
  await tester.pumpWidget(DesiPlateApp(state: state, photos: FakePhotos()));
  await state.start();
  await tester.pumpAndSettle();
  return state;
}

Future<void> openSettings(WidgetTester tester) async {
  await tester.tap(find.byKey(const Key('menu')));
  await tester.pumpAndSettle();
  await tester.tap(find.byKey(const Key('open-settings')));
  await tester.pumpAndSettle();
}

void main() {
  setUpAll(loadStrings);
  tearDown(() => S.setLanguage('en'));

  testWidgets('settings: Ramadan mode turns the meals into suhoor, iftar and night snack',
      (tester) async {
    final backend = FakeBackend()
      ..on('GET /me', meWith())
      ..on('PUT /me/settings', meWith(ramadanMode: true));
    await startApp(tester, backend);
    expect(find.byKey(const Key('ramadan-note')), findsNothing);

    await openSettings(tester);
    await tester.tap(find.byKey(const Key('ramadan-switch')));
    await tester.pumpAndSettle();
    expect(backend.callsTo('PUT', '/me/settings').single.body, {'ramadan_mode': true});
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('ramadan-switch'))).value, isTrue);

    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('ramadan-note')), findsOneWidget);
    expect(find.text(S.ramadanNote), findsOneWidget);

    await tester.tap(find.byKey(const Key('scan-meal')));
    await tester.pumpAndSettle();
    for (final type in ['suhoor', 'iftar', 'night_snack']) {
      expect(find.byKey(Key('meal-$type')), findsOneWidget);
    }
    expect(find.byKey(const Key('meal-breakfast')), findsNothing);
  });

  testWidgets('Ramadan: the offer appears once; "not now" tells the server', (tester) async {
    final backend = FakeBackend()
      ..on('GET /me', meWith(promptDue: true))
      ..on('PUT /me/settings', meWith());
    await startApp(tester, backend);

    expect(find.byKey(const Key('ramadan-offer')), findsOneWidget);
    await tester.tap(find.byKey(const Key('ramadan-not-now')));
    await tester.pumpAndSettle();
    expect(backend.callsTo('PUT', '/me/settings').single.body, {'dismiss_ramadan_prompt': true});
    expect(find.byKey(const Key('ramadan-offer')), findsNothing);
  });

  testWidgets('settings: language change goes to the server and the app follows it',
      (tester) async {
    final ur = meWith();
    ur['user'] = {...ur['user'] as Map<String, dynamic>, 'language': 'ur'};
    final backend = FakeBackend()
      ..on('GET /me', meWith())
      ..on('PUT /me/settings', ur);
    final state = await startApp(tester, backend);

    await openSettings(tester);
    await tester.tap(find.text(S.languageUrdu));
    await tester.pumpAndSettle();

    expect(backend.callsTo('PUT', '/me/settings').single.body, {'language': 'ur'});
    expect(state.language, 'ur');
    expect(find.text(readStringTables()['ur']!['scanMeal']!), findsOneWidget); // back on home
  });

  testWidgets('no internet when scanning: the photo waits on the phone', (tester) async {
    final backend = FakeBackend()..on('GET /me', meWith());
    final state = await startApp(tester, backend);
    backend.routes['POST /scans'] = networkDown;

    await tester.tap(find.byKey(const Key('scan-meal')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('take-photo')));
    await tester.pumpAndSettle();

    final queued = state.queue.items.single;
    expect(queued.isScan, isTrue);
    expect(queued.status, QueueStatus.waiting);
    expect(find.text(S.savedOffline), findsOneWidget);
    expect(find.byKey(const Key('scan-meal')), findsOneWidget); // back on home
    expect(find.byKey(Key('queued-${queued.id}')), findsOneWidget);
    expect(find.text(S.waitingToSend), findsOneWidget);
  });

  testWidgets('no internet when adding by hand: search the phone, save the meal for later',
      (tester) async {
    final backend = FakeBackend()..on('GET /me', meWith());
    final state = await startApp(tester, backend);
    expect(state.foodCache.isEmpty, isFalse); // downloaded after sign-in
    backend.routes['GET /foods/search'] = networkDown;
    backend.routes['POST /meals/manual'] = networkDown;

    await tester.tap(find.byKey(const Key('add-manual')));
    await tester.pumpAndSettle(); // search opens by itself
    await tester.enterText(find.byKey(const Key('food-search')), 'chawal');
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('offline-search')), findsOneWidget);
    await tester.tap(find.byKey(const Key('result-rice_plain')));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('get-result')));
    await tester.pumpAndSettle();

    final queued = state.queue.items.single;
    expect(queued.kind, 'manual');
    expect(queued.items.single['food_code'], 'rice_plain');
    expect(find.text(S.mealSavedOffline), findsOneWidget);
    expect(find.byKey(Key('queued-${queued.id}')), findsOneWidget);
  });

  testWidgets('a queued photo that is ready shows a notice and opens the check screen',
      (tester) async {
    final scan = fixture('scan');
    final backend = FakeBackend()
      ..on('GET /me', meWith())
      ..on('POST /scans', scan)
      ..on('GET /scans/${scan['id']}', scan);
    final files = MemoryFiles();
    await OfflineQueue(files).addScan(tinyPng, 'lunch');

    final state = await startApp(tester, backend, files: files); // start sends the queue
    expect(state.queue.items.single.status, QueueStatus.ready);
    expect(find.byKey(const Key('ready-notice')), findsOneWidget);

    await tester.tap(find.byKey(const Key('open-ready')));
    await tester.pumpAndSettle();
    expect(find.byType(ConfirmScreen), findsOneWidget);
    expect(state.readyNotice, isFalse);
  });

  testWidgets('opens without internet on the profile saved last time', (tester) async {
    final files = MemoryFiles();
    await files.writeText('me.json', jsonEncode(meWith()));
    final backend = FakeBackend()
      ..routes['GET /me'] = networkDown
      ..routes['GET /summary/day'] = networkDown
      ..routes['GET /foods'] = networkDown;
    await startApp(tester, backend, files: files);

    expect(find.byKey(const Key('offline-banner')), findsOneWidget);
    expect(find.byKey(const Key('scan-meal')), findsOneWidget);
    expect(find.text(S.networkError), findsNothing); // the banner says it more kindly
  });

  testWidgets('sign out warns about meals not sent, then deletes them', (tester) async {
    final backend = FakeBackend()
      ..on('GET /me', meWith())
      ..on('POST /auth/logout', null, status: 204);
    final files = MemoryFiles();
    final state = await startApp(tester, backend, files: files);
    backend.routes['POST /meals/manual'] = networkDown;
    await state.queueManual('snack', const [], ['Chai']);
    await tester.pumpAndSettle();

    await openSettings(tester);
    await tester.tap(find.byKey(const Key('sign-out')));
    await tester.pumpAndSettle();
    expect(find.text(S.fill(S.signOutQueued, {'n': 1})), findsOneWidget);
    await tester.tap(find.byKey(const Key('confirm-sign-out')));
    await tester.pumpAndSettle();

    expect(state.stage, Stage.signedOut);
    expect(state.queue.isEmpty, isTrue);
    expect(await files.list(''), isEmpty);
  });
}
