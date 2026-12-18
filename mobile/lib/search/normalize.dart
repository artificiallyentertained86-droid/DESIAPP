import 'normalize_table.dart';

/// The server's food-search normalisation (backend/app/foods/normalize.py), for offline search.
///
/// Lower case, strip accents and Urdu diacritics, unify Arabic-keyboard letter forms, turn
/// punctuation into spaces and collapse repeated Latin letters (daal = dal). Characters that
/// need Unicode decomposition come from [normalizeTable]; test/fixtures/normalize_cases.json
/// (exported from the server) checks both sides give the same answers.
final _dropped = RegExp(r'[\p{Mn}\p{Cf}]', unicode: true);
final _letterOrDigit = RegExp(r'[\p{L}\p{N}]', unicode: true);
final _repeatedLatin = RegExp(r'([a-z])\1+');
final _spaces = RegExp(r'\s+');

String normalize(String text) {
  final out = StringBuffer();
  for (final rune in text.runes) {
    final mapped = normalizeTable[rune];
    if (mapped != null) {
      out.write(mapped);
      continue;
    }
    final ch = String.fromCharCode(rune);
    if (_dropped.hasMatch(ch)) continue;
    out.write(_letterOrDigit.hasMatch(ch) ? ch.toLowerCase() : ' ');
  }
  return out
      .toString()
      .replaceAllMapped(_repeatedLatin, (m) => m[1]!)
      .replaceAll(_spaces, ' ')
      .trim();
}
