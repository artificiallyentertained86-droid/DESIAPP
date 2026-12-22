import 'package:desiplate/api/models.dart';
import 'package:desiplate/screens/confirm_screen.dart';
import 'package:desiplate/screens/result_screen.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'helpers.dart';
import 'screens_test.dart' show showScreen;

void main() {
  setUpAll(loadStrings);

  testWidgets('wrong result: needs a reason and consent, then sends and thanks', (tester) async {
    final meal = Meal.fromJson(fixture('meal_preview'));
    final sent = <(String, String?)>[];
    await showScreen(
      tester,
      FakeBackend(),
      ResultScreen(
        meal: meal,
        onSave: () async => meal,
        onReport: (reason, comment) async => sent.add((reason, comment)),
      ),
    );

    await tester.tap(find.byKey(const Key('wrong-result')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('report-sheet')), findsOneWidget);
    Future<void> trySend() async {
      await tester.tap(find.byKey(const Key('send-report')));
      await tester.pumpAndSettle();
    }

    await trySend(); // nothing chosen: the button does nothing
    await tester.tap(find.byKey(const Key('reason-wrong_amount')));
    await tester.pump();
    await trySend(); // no consent yet
    expect(sent, isEmpty);

    await tester.enterText(find.byKey(const Key('report-comment')), '  One roti, not two  ');
    await tester.tap(find.byKey(const Key('report-consent')));
    await tester.pump();
    await trySend();

    expect(sent.single, ('wrong_amount', 'One roti, not two'));
    expect(find.byKey(const Key('report-sheet')), findsNothing);
    expect(find.text(S.reportThanks), findsOneWidget);
  });

  testWidgets('without a report action there is no button', (tester) async {
    final meal = Meal.fromJson(fixture('meal_preview'));
    await showScreen(tester, FakeBackend(), ResultScreen(meal: meal, onSave: () async => meal));
    expect(find.byKey(const Key('wrong-result')), findsNothing);
  });

  testWidgets('the report from a scan goes to the server with the checked items',
      (tester) async {
    final scan = Scan.fromJson(fixture('scan'));
    final backend = FakeBackend()
      ..on('POST /scans/${scan.id}/confirm', fixture('meal_preview'))
      ..on('POST /reports', {'id': 'r1', 'status': 'open'}, status: 201);
    await showScreen(
        tester, backend, ConfirmScreen(mealType: 'lunch', scan: scan, photo: tinyPng));

    await tester.tap(find.byKey(const Key('get-result')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('wrong-result')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('reason-wrong_food')));
    await tester.tap(find.byKey(const Key('report-consent')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('send-report')));
    await tester.pumpAndSettle();

    final body = backend.callsTo('POST', '/reports').single.body as Map<String, dynamic>;
    expect(body['scan_id'], scan.id);
    expect(body['reason'], 'wrong_food');
    expect(body['consent'], isTrue);
    expect(body.containsKey('comment'), isFalse);
    expect((body['items'] as List).length, scan.items.length);
    expect((body['items'] as List).first['scan_item_id'], scan.items.first.id);
  });
}
