import 'dart:convert';
import 'dart:io';

import 'package:desiplate/search/normalize.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('the phone normalises food names exactly like the server', () {
    // Exported by backend/tests/test_app_contract.py from app/foods/normalize.py.
    final cases = (jsonDecode(File('test/fixtures/normalize_cases.json').readAsStringSync()) as List)
        .cast<Map<String, dynamic>>();
    expect(cases, isNotEmpty);
    for (final c in cases) {
      expect(normalize(c['input'] as String), c['expected'], reason: jsonEncode(c['input']));
    }
  });
}
