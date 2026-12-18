import 'dart:convert';

import 'package:desiplate/app_state.dart';
import 'package:desiplate/share_file.dart';
import 'package:desiplate/storage/local_files.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'helpers.dart';
import 'm6_screens_test.dart' show meWith, openSettings, startApp;

void main() {
  setUpAll(loadStrings);

  testWidgets('download my data: the export goes to the share sheet as a file', (tester) async {
    final shared = <(String, String)>[];
    shareText = (name, text) async => shared.add((name, text));
    final backend = FakeBackend()
      ..on('GET /me', meWith())
      ..on('GET /me/export', {'format': 'desiplate-export-1', 'meals': <dynamic>[]});
    await startApp(tester, backend);

    await openSettings(tester);
    await tester.scrollUntilVisible(find.byKey(const Key('download-data')), 200);
    await tester.tap(find.byKey(const Key('download-data')));
    await tester.pumpAndSettle();

    expect(shared.single.$1, 'desiplate-my-data.json');
    expect(shared.single.$2, contains('desiplate-export-1'));
  });

  testWidgets('delete my account: asks first, then clears the server and the phone',
      (tester) async {
    final backend = FakeBackend()
      ..on('GET /me', meWith())
      ..on('DELETE /me', null, status: 204);
    final files = MemoryFiles();
    final state = await startApp(tester, backend, files: files);
    await state.queueManual('snack', const [], ['Chai']);
    await tester.pumpAndSettle();

    await openSettings(tester);
    await tester.scrollUntilVisible(find.byKey(const Key('delete-account')), 200);
    await tester.tap(find.byKey(const Key('delete-account')));
    await tester.pumpAndSettle();
    expect(find.text(S.deleteAccountBody), findsOneWidget);

    // "Cancel" deletes nothing.
    await tester.tap(find.text(S.cancel));
    await tester.pumpAndSettle();
    expect(backend.callsTo('DELETE', '/me'), isEmpty);

    await tester.tap(find.byKey(const Key('delete-account')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('confirm-delete-account')));
    await tester.pumpAndSettle();

    expect(backend.callsTo('DELETE', '/me'), hasLength(1));
    expect(backend.callsTo('POST', '/auth/logout'), isEmpty); // nothing left to sign out of
    expect(state.stage, Stage.signedOut);
    expect(state.api.signedIn, isFalse);
    expect(await files.list(''), isEmpty);
    expect(find.text(S.accountDeleted), findsOneWidget);
  });

  testWidgets('without internet the account buttons are off', (tester) async {
    final files = MemoryFiles();
    final backend = FakeBackend()..on('GET /me', null, status: 503);
    await files.writeText('me.json', jsonEncode(meWith())); // the profile saved last time
    await startApp(tester, backend, files: files);

    await openSettings(tester);
    await tester.scrollUntilVisible(find.byKey(const Key('delete-account')), 200);
    expect(tester.widget<TextButton>(find.byKey(const Key('delete-account'))).onPressed, isNull);
    expect(tester.widget<ListTile>(find.byKey(const Key('download-data'))).enabled, isFalse);
  });
}
