import 'dart:convert';

import '../api/api_client.dart';
import '../api/models.dart';
import '../search/normalize.dart';
import '../storage/local_files.dart';

/// The whole food table kept on the phone, for search without internet (DECISIONS D6.9).
///
/// It is downloaded once per language and then only when the server says it changed
/// (ETag / 304), so a normal day costs one small request.
class FoodCache {
  FoodCache(this._files);

  static const fileName = 'foods.json';

  final LocalFiles _files;
  String? _lang;
  String? _etag;
  List<_Entry> _entries = const [];

  bool get isEmpty => _entries.isEmpty;
  String? get language => _lang;

  /// Read the saved table, if any.
  Future<void> load() async {
    final raw = await _files.readText(fileName);
    if (raw == null) return;
    try {
      final saved = jsonDecode(raw) as Map<String, dynamic>;
      _use(saved['lang'] as String, saved['etag'] as String?,
          saved['body'] as Map<String, dynamic>);
    } catch (_) {
      await _files.delete(fileName); // damaged: download it again
    }
  }

  /// Download the table if it changed or the language did. Network errors are left to the caller.
  Future<void> refresh(ApiClient api, String lang) async {
    final list = await api.allFoods(lang, etag: lang == _lang ? _etag : null);
    if (list == null) return; // 304: what we have is current
    _use(lang, list.etag, list.body);
    await _files.writeText(fileName, jsonEncode({'lang': lang, 'etag': list.etag, 'body': list.body}));
  }

  void _use(String lang, String? etag, Map<String, dynamic> body) {
    _lang = lang;
    _etag = etag;
    _entries = [
      for (final j in (body['foods'] as List).cast<Map<String, dynamic>>())
        _Entry(
          Food.fromJson(j),
          {
            ...(j['search_names'] as List? ?? const []).cast<String>(),
            normalize(j['name'] as String),
          }.where((n) => n.isNotEmpty).toList(),
        ),
    ];
  }

  /// The food with this code, if the phone has it (for example roti, to put carbs in roti).
  Food? byCode(String code) => _entries.where((e) => e.food.code == code).firstOrNull?.food;

  /// Best matches first: exact name, then names that start with the query, then a word that
  /// does, then names that contain it. Simpler than the server (no spelling-mistake matching),
  /// which is why the app asks the server first when it can.
  List<Food> search(String query, {int limit = 20}) {
    final q = normalize(query);
    if (q.isEmpty) return const [];
    final words = q.split(' ');
    final scored = <(int, int, Food)>[];
    for (final entry in _entries) {
      int? best;
      var length = 0;
      for (final name in entry.names) {
        final score = name == q
            ? 0
            : name.startsWith(q)
                ? 1
                : name.contains(' $q')
                    ? 2
                    : name.contains(q)
                        ? 3
                        : words.every(name.contains)
                            ? 4
                            : null;
        if (score != null && (best == null || score < best || (score == best && name.length < length))) {
          best = score;
          length = name.length;
        }
      }
      if (best != null) scored.add((best, length, entry.food));
    }
    scored.sort((a, b) => a.$1 != b.$1 ? a.$1.compareTo(b.$1) : a.$2.compareTo(b.$2));
    return [for (final s in scored.take(limit)) s.$3];
  }

  Future<void> clear() async {
    _lang = null;
    _etag = null;
    _entries = const [];
    await _files.delete(fileName);
  }
}

class _Entry {
  const _Entry(this.food, this.names);

  final Food food;
  final List<String> names;
}
