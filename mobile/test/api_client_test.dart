import 'package:desiplate/api/api_client.dart';
import 'package:desiplate/api/token_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'helpers.dart';

const signedIn = Tokens(access: 'old-access', refresh: 'old-refresh');

void main() {
  setUpAll(loadStrings);

  test('health check', () async {
    final backend = FakeBackend()..on('GET /health', {'status': 'ok', 'database': 'ok', 'version': '1'});
    expect(await backend.api().health(), BackendStatus.ok);
    final down = ApiClient(
      baseUrl: 'http://test',
      httpClient: MockClient((_) async => throw http.ClientException('offline')),
    );
    expect(await down.health(), BackendStatus.unreachable);
  });

  test('sign-in stores tokens and sends them afterwards', () async {
    final backend = FakeBackend()
      ..on('POST /auth/otp/request', null, status: 204)
      ..on('POST /auth/otp/verify', fixture('tokens'))
      ..on('GET /me', meWithoutProfile());
    final api = backend.api();
    await api.requestCode('a@example.com');
    final isNew = await api.verifyCode('a@example.com', '123456', consent: true, language: 'ur');
    expect(isNew, isTrue);
    expect(api.signedIn, isTrue);
    expect(backend.calls[1].body, {
      'email': 'a@example.com',
      'code': '123456',
      'consent': true,
      'language': 'ur',
    });
    await api.me();
    expect(backend.calls.last.headers['Authorization'], 'Bearer test-access');
  });

  test('expired access token is refreshed once and the call retried', () async {
    final backend = FakeBackend();
    var meCalls = 0;
    backend.routes['GET /me'] = (call) {
      meCalls++;
      if (call.headers['Authorization'] == 'Bearer old-access') {
        return FakeBackend.json(
            {'error': {'code': 'token_expired', 'message': 'Session expired'}}, status: 401);
      }
      return FakeBackend.json(fixture('me'));
    };
    backend.on('POST /auth/refresh', fixture('tokens'));
    final store = MemoryTokenStore(signedIn);
    final api = ApiClient(baseUrl: 'http://test', httpClient: backend.client, tokens: store);
    await api.loadTokens();

    final me = await api.me();
    expect(me.targets!.kcalDay, 2633);
    expect(meCalls, 2);
    expect(backend.callsTo('POST', '/auth/refresh').single.body, {'refresh_token': 'old-refresh'});
    expect(store.tokens!.access, 'test-access');
  });

  test('failed refresh ends the session', () async {
    final backend = FakeBackend()
      ..on('GET /me', {'error': {'code': 'token_expired', 'message': 'x'}}, status: 401)
      ..on('POST /auth/refresh', {'error': {'code': 'token_invalid', 'message': 'x'}}, status: 401);
    final store = MemoryTokenStore(signedIn);
    final api = ApiClient(baseUrl: 'http://test', httpClient: backend.client, tokens: store);
    await api.loadTokens();
    var signedOut = false;
    api.onSignedOut = () => signedOut = true;

    await expectLater(api.me(), throwsA(isA<ApiException>()));
    expect(signedOut, isTrue);
    expect(api.signedIn, isFalse);
    expect(store.tokens, isNull);
  });

  test('errors keep the API code and message', () async {
    final backend = FakeBackend()..on('GET /me', fixture('error'), status: 404);
    try {
      await backend.api(tokens: signedIn).me();
      fail('expected an error');
    } on ApiException catch (e) {
      expect(e.status, 404);
      expect(e.code, 'not_found');
      expect(e.message, isNotEmpty);
    }
  });

  test('network failure is a network error', () async {
    final api = ApiClient(
      baseUrl: 'http://test',
      httpClient: MockClient((_) async => throw http.ClientException('offline')),
    );
    await expectLater(
      api.requestCode('a@example.com'),
      throwsA(isA<ApiException>().having((e) => e.isNetwork, 'isNetwork', isTrue)),
    );
  });

  test('upload accepts a 202 pending scan, then polls until ready', () async {
    final pending = {...fixture('scan'), 'status': 'pending', 'items': <dynamic>[]};
    final backend = FakeBackend()..on('POST /scans', pending, status: 202);
    var polls = 0;
    backend.routes['GET /scans/*'] = (_) {
      polls++;
      return FakeBackend.json(polls < 2 ? pending : fixture('scan'));
    };
    final api = backend.api(tokens: signedIn);
    await api.loadTokens();
    final scan = await api.uploadScan(tinyPng, 'lunch');
    expect(scan.isPending, isTrue);
    final ready = await api.waitForScan(scan, every: Duration.zero);
    expect(ready.status, 'ready');
    expect(ready.items, hasLength(2));
    expect(polls, 2);
  });

  test('item JSON: portion or grams, oil and scan link', () {
    expect(
      const ItemInput(foodCode: 'roti_wheat', portionUnit: 'roti', portionCount: 2, scanItemId: 's1')
          .toJson(),
      {'food_code': 'roti_wheat', 'portion_unit': 'roti', 'portion_count': 2, 'scan_item_id': 's1'},
    );
    expect(
      const ItemInput(foodCode: 'chicken_karahi', grams: 150, fatLevel: 'high').toJson(),
      {'food_code': 'chicken_karahi', 'grams': 150, 'fat_level': 'high'},
    );
  });
}
