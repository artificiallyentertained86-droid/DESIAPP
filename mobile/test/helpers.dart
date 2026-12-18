import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:desiplate/api/api_client.dart';
import 'package:desiplate/api/token_store.dart';
import 'package:desiplate/photo_source.dart';
import 'package:desiplate/strings.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// The app's own translation files (assets/i18n), as the phone loads them.
Map<String, Map<String, String>> readStringTables() => {
      for (final lang in S.languages)
        lang: (jsonDecode(File('assets/i18n/$lang.json').readAsStringSync()) as Map<String, dynamic>)
            .cast<String, String>(),
    };

/// Call in setUpAll: UI text in English unless a test changes it.
void loadStrings() {
  S.useTables(readStringTables());
  S.setLanguage('en');
}

/// A real API response saved by backend/tests/test_app_contract.py.
Map<String, dynamic> fixture(String name) =>
    jsonDecode(File('test/fixtures/$name.json').readAsStringSync()) as Map<String, dynamic>;

/// The signed-in user before profile setup.
Map<String, dynamic> meWithoutProfile() => {
      ...fixture('me'),
      'profile': null,
      'targets': null,
      'meal_budgets': <dynamic>[],
      'warnings': <dynamic>[],
      'eligibility': {'eligible': false, 'reason': 'no_profile', 'message': null},
    };

/// A recorded request, with its JSON body decoded when there is one.
class Call {
  Call(this.method, this.path, this.body, this.headers);

  final String method;
  final String path;
  final Object? body;
  final Map<String, String> headers;
}

typedef Handler = http.Response Function(Call call);

/// Answers requests by "METHOD /path" (path without /v1); records every call.
class FakeBackend {
  final Map<String, Handler> routes = {};
  final List<Call> calls = [];

  void on(String route, Object? body, {int status = 200}) {
    routes[route] = (_) => json(body, status: status);
  }

  static http.Response json(Object? body, {int status = 200}) => http.Response.bytes(
        body == null ? <int>[] : utf8.encode(jsonEncode(body)),
        status,
        headers: {'content-type': 'application/json'},
      );

  MockClient get client => MockClient((request) async {
        final path = request.url.path.replaceFirst('/v1', '');
        Object? body;
        final type = request.headers['content-type'] ?? '';
        if (type.startsWith('application/json') && request.body.isNotEmpty) {
          body = jsonDecode(request.body);
        }
        final call = Call(request.method, path, body, request.headers);
        calls.add(call);
        final handler = routes['${request.method} $path'] ??
            routes.entries
                .where((e) => e.key.endsWith('*') &&
                    '${request.method} $path'.startsWith(e.key.substring(0, e.key.length - 1)))
                .map((e) => e.value)
                .firstOrNull;
        if (handler == null) {
          return json({'error': {'code': 'not_found', 'message': 'no route in test'}}, status: 404);
        }
        return handler(call);
      });

  List<Call> callsTo(String method, String path) =>
      calls.where((c) => c.method == method && c.path == path).toList();

  ApiClient api({Tokens? tokens}) => ApiClient(
        baseUrl: 'http://test',
        httpClient: client,
        tokens: MemoryTokenStore(tokens),
      );
}

/// A 1 x 1 PNG, so Image.memory has a real picture to show.
final Uint8List tinyPng = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
);

class FakePhotos implements PhotoSource {
  int taken = 0;

  @override
  Future<Uint8List?> takePhoto() async {
    taken++;
    return tinyPng;
  }

  @override
  Future<Uint8List?> pickFromGallery() async => tinyPng;
}

/// A tall test window, so long screens need no scrolling.
void useTallScreen(WidgetTester tester) {
  tester.view.physicalSize = const Size(900, 2400);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
}
