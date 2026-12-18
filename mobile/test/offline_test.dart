import 'dart:convert';

import 'package:desiplate/api/api_client.dart';
import 'package:desiplate/api/token_store.dart';
import 'package:desiplate/offline/food_cache.dart';
import 'package:desiplate/offline/offline_queue.dart';
import 'package:desiplate/storage/local_files.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import 'helpers.dart';

const signedIn = Tokens(access: 'a', refresh: 'r');

/// A clock the test moves by hand.
class TestClock {
  DateTime now = DateTime(2026, 12, 18, 13, 5);

  DateTime call() => now;
}

Future<ApiClient> signedInApi(FakeBackend backend) async {
  final api = backend.api(tokens: signedIn);
  await api.loadTokens();
  return api;
}

http.Response networkDown(Call _) => throw http.ClientException('offline');

void main() {
  setUpAll(loadStrings);

  group('offline queue', () {
    late MemoryFiles files;
    late TestClock clock;
    late OfflineQueue queue;

    setUp(() {
      files = MemoryFiles();
      clock = TestClock();
      queue = OfflineQueue(files, clock: clock.call);
    });

    test('waits 30 s after the first failure, doubling up to 15 minutes', () {
      expect(OfflineQueue.waitAfter(1), const Duration(seconds: 30));
      expect(OfflineQueue.waitAfter(2), const Duration(seconds: 60));
      expect(OfflineQueue.waitAfter(5), const Duration(minutes: 8));
      expect(OfflineQueue.waitAfter(6), const Duration(minutes: 15));
      expect(OfflineQueue.waitAfter(40), const Duration(minutes: 15));
    });

    test('a manual meal is sent with its own day and then removed', () async {
      final backend = FakeBackend()..on('POST /meals/manual', fixture('meal_saved'));
      final queued = await queue.addManual(
          'lunch', const [ItemInput(foodCode: 'roti_wheat', grams: 80)], ['Roti']);
      clock.now = clock.now.add(const Duration(days: 1)); // sent the next day

      final run = await queue.process(await signedInApi(backend));

      expect(run.mealsSaved, 1);
      expect(queue.isEmpty, isTrue);
      expect(await files.list('queue/'), isEmpty);
      final body = backend.callsTo('POST', '/meals/manual').single.body as Map<String, dynamic>;
      expect(body['logged_on'], '2026-12-18');
      expect(body['save'], isTrue);
      expect(body['meal_type'], 'lunch');
      expect(body['client_ref'], queued.id); // the server saves a repeat only once (D7.10)
      expect(queued.id, matches(RegExp(r'^[A-Za-z0-9._-]{1,64}$')));
      expect((body['items'] as List).single, {'food_code': 'roti_wheat', 'grams': 80.0});
    });

    test('no internet: the meal stays, with a longer wait each time', () async {
      final backend = FakeBackend()..routes['POST /meals/manual'] = networkDown;
      final api = await signedInApi(backend);
      await queue.addManual('lunch', const [ItemInput(foodCode: 'roti_wheat', grams: 80)], ['Roti']);

      await queue.process(api);
      final meal = queue.items.single;
      expect(meal.status, QueueStatus.waiting);
      expect(meal.attempts, 1);
      expect(meal.nextTry, clock.now.add(const Duration(seconds: 30)));

      await queue.process(api); // too early: not tried again
      expect(backend.callsTo('POST', '/meals/manual'), hasLength(1));

      clock.now = clock.now.add(const Duration(seconds: 31));
      await queue.process(api);
      expect(queue.items.single.attempts, 2);
      expect(queue.items.single.nextTry, clock.now.add(const Duration(seconds: 60)));

      await queue.process(api, force: true); // "try again" ignores the wait
      expect(backend.callsTo('POST', '/meals/manual'), hasLength(3));
    });

    test('a refused meal is marked failed with the server message, not retried', () async {
      final backend = FakeBackend()
        ..on('POST /meals/manual',
            {'error': {'code': 'validation_error', 'message': 'logged_on must be a recent date'}},
            status: 422);
      final api = await signedInApi(backend);
      await queue.addManual('lunch', const [ItemInput(foodCode: 'roti_wheat', grams: 80)], ['Roti']);

      await queue.process(api);
      expect(queue.items.single.status, QueueStatus.failed);
      expect(queue.items.single.error, 'logged_on must be a recent date');
      await queue.process(api, force: true);
      expect(backend.callsTo('POST', '/meals/manual'), hasLength(1));
    });

    test('a photo is sent with the time it was taken and becomes ready to check', () async {
      final backend = FakeBackend()..on('POST /scans', fixture('scan'));
      await queue.addScan(tinyPng, 'lunch');
      expect(await files.list('queue/'), hasLength(2)); // the entry and the photo

      clock.now = clock.now.add(const Duration(hours: 2));
      final run = await queue.process(await signedInApi(backend));

      final meal = queue.items.single;
      expect(meal.status, QueueStatus.ready);
      expect(meal.scanId, fixture('scan')['id']);
      expect(run.nowReady.single.id, meal.id);
      expect(await files.list('queue/'), ['queue/${meal.id}.json']); // photo deleted once sent
      expect(backend.calls.single.path, '/scans');
    });

    test('a photo still being analysed is checked again later', () async {
      final pending = {...fixture('scan'), 'status': 'pending', 'items': <dynamic>[]};
      final scanId = pending['id'];
      final backend = FakeBackend()
        ..on('POST /scans', pending, status: 202)
        ..on('GET /scans/$scanId', fixture('scan'));
      final api = await signedInApi(backend);
      await queue.addScan(tinyPng, 'dinner');

      await queue.process(api);
      expect(queue.items.single.status, QueueStatus.analysing);

      clock.now = clock.now.add(const Duration(seconds: 31));
      final run = await queue.process(api);
      expect(queue.items.single.status, QueueStatus.ready);
      expect(run.nowReady, hasLength(1));
      expect(backend.callsTo('POST', '/scans'), hasLength(1)); // not uploaded twice
    });

    test('the queue survives the app closing', () async {
      await queue.addManual('snack', const [ItemInput(foodCode: 'chai_sugar', portionUnit: 'cup', portionCount: 1)], ['Chai']);
      await queue.addScan(tinyPng, 'lunch');

      final reopened = OfflineQueue(files, clock: clock.call);
      await reopened.load();
      expect(reopened.items.map((m) => m.kind), ['manual', 'scan']);
      expect(reopened.items.first.foodNames, ['Chai']);
      expect(ItemInput.fromJson(reopened.items.first.items.single).toJson(),
          {'food_code': 'chai_sugar', 'portion_unit': 'cup', 'portion_count': 1.0});
    });

    test('a damaged entry is dropped instead of blocking the queue', () async {
      await files.writeText('queue/bad.json', '{not json');
      await queue.addManual('snack', const [ItemInput(foodCode: 'chai_sugar', grams: 150)], ['Chai']);
      final reopened = OfflineQueue(files, clock: clock.call);
      await reopened.load();
      expect(reopened.items, hasLength(1));
      expect(await files.list('queue/bad'), isEmpty);
    });
  });

  group('food cache', () {
    http.Response foods(Call call) => http.Response.bytes(
          utf8.encode(jsonEncode(fixture('foods'))),
          200,
          headers: {'content-type': 'application/json', 'etag': '"v1"'},
        );

    test('downloads once, then only asks whether it changed', () async {
      var notModified = false;
      final backend = FakeBackend();
      backend.routes['GET /foods'] = (call) => notModified ? http.Response('', 304) : foods(call);
      final api = await signedInApi(backend);
      final files = MemoryFiles();
      final cache = FoodCache(files);

      await cache.refresh(api, 'en');
      expect(cache.isEmpty, isFalse);
      expect(backend.calls.last.headers['If-None-Match'], isNull);

      notModified = true;
      await cache.refresh(api, 'en');
      expect(backend.calls.last.headers['If-None-Match'], '"v1"');
      expect(cache.search('roti'), isNotEmpty);

      // A new language downloads the table again, without the old version.
      notModified = false;
      await cache.refresh(api, 'ur');
      expect(backend.calls.last.headers['If-None-Match'], isNull);
      expect(backend.calls.last.path, '/foods');
    });

    test('finds foods offline in English, Roman Urdu and Urdu', () async {
      final backend = FakeBackend()..routes['GET /foods'] = foods;
      final cache = FoodCache(MemoryFiles());
      await cache.refresh(await signedInApi(backend), 'en');

      for (final query in ['rice', 'Chawal', 'چاول', 'sada chawal']) {
        expect(cache.search(query).first.code, 'rice_plain', reason: query);
      }
      expect(cache.search('karahi').first.code, 'chicken_karahi');
      expect(cache.search('chaai').first.code, 'chai_sugar'); // repeated letters collapse
      expect(cache.search('!!!'), isEmpty);
      expect(cache.search('pizza'), isEmpty);
    });

    test('is kept on the phone between launches', () async {
      final backend = FakeBackend()..routes['GET /foods'] = foods;
      final files = MemoryFiles();
      await FoodCache(files).refresh(await signedInApi(backend), 'en');

      final reopened = FoodCache(files);
      await reopened.load();
      expect(reopened.language, 'en');
      expect(reopened.search('roti').first.code, 'roti_wheat');
    });
  });
}
