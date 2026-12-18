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
    return Container(
      key: Key('verdict-${verdict.code}'),
      width: double.infinity,
      padding: const EdgeInsets.symmetric(vertical: 20, horizontal: 16),
      decoration: BoxDecoration(
        color: verdictColor(verdict.code),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        children: [
          Icon(verdictIcon(verdict.code), color: fg, size: 40, semanticLabel: verdict.label),
          const SizedBox(width: 16),
          Expanded(
            child: Text(
              verdict.label,
              style: Theme.of(context)
                  .textTheme
                  .headlineSmall
                  ?.copyWith(color: fg, fontWeight: FontWeight.bold),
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
