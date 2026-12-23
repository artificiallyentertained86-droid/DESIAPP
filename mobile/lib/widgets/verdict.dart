import 'package:flutter/material.dart';

import '../api/models.dart';

// The colour is never the only signal: each verdict also has an icon and words (section 9).
const _green = Color(0xFF2E7D32);
const _yellow = Color(0xFFF9A825);
const _red = Color(0xFFC62828);
const _grey = Color(0xFF616161);

Color verdictColor(String code) => switch (code) {
      'green' => _green,
      'yellow' => _yellow,
      'red' => _red,
      _ => _grey,
    };

Color verdictTextColor(String code) => code == 'yellow' ? Colors.black : Colors.white;

IconData verdictIcon(String code) => switch (code) {
      'green' => Icons.check_circle,
      'yellow' => Icons.error_outline,
      'red' => Icons.do_not_disturb_on,
      _ => Icons.info_outline,
    };

/// The large badge on the result screen: colour, icon and the verdict's words.
class VerdictBadge extends StatelessWidget {
  const VerdictBadge({super.key, required this.verdict});

  final Verdict verdict;

  @override
  Widget build(BuildContext context) {
    final fg = verdictTextColor(verdict.code);
    final (bg, ink) = verdictTint(verdict.code);
    return Container(
      key: Key('verdict-${verdict.code}'),
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(20)),
      child: Row(
        children: [
          CircleAvatar(
            radius: 28,
            backgroundColor: verdictColor(verdict.code),
            child: Icon(verdictIcon(verdict.code), color: fg, size: 32, semanticLabel: verdict.label),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Text(
              verdict.label,
              style: Theme.of(context).textTheme.headlineSmall?.copyWith(color: ink),
            ),
          ),
        ],
      ),
    );
  }
}

/// A small dot with an icon, for lists (home, diary).
class VerdictDot extends StatelessWidget {
  const VerdictDot({super.key, required this.code, this.label});

  final String code;
  final String? label;

  @override
  Widget build(BuildContext context) {
    return CircleAvatar(
      radius: 16,
      backgroundColor: verdictColor(code),
      child: Icon(
        verdictIcon(code),
        size: 20,
        color: verdictTextColor(code),
        semanticLabel: label ?? code,
      ),
    );
  }
}

/// Soft background and dark text for each verdict, for pills and cards (M9 look).
(Color, Color) verdictTint(String code) => switch (code) {
      'green' => (const Color(0xFFE3F1E7), const Color(0xFF1E6B3E)),
      'yellow' => (const Color(0xFFFCEBC8), const Color(0xFF7A4E00)),
      'red' => (const Color(0xFFFBE3E1), const Color(0xFF9B1C14)),
      _ => (const Color(0xFFECEAE4), const Color(0xFF3D4740)),
    };

/// A small rounded label with the verdict's words, for lists.
class VerdictPill extends StatelessWidget {
  const VerdictPill({super.key, required this.code, required this.label});

  final String code;
  final String label;

  @override
  Widget build(BuildContext context) {
    final (bg, ink) = verdictTint(code);
    return Container(
      constraints: const BoxConstraints(maxWidth: 120),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(12)),
      child: Text(
        label,
        maxLines: 2,
        textAlign: TextAlign.center,
        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: ink),
      ),
    );
  }
}
