import 'package:flutter/material.dart';

/// The DesiPlate look (M9 redesign, DECISIONS D9.6): deep green and saffron on a warm
/// off-white, large rounded cards, big touch targets.
class Palette {
  Palette._();

  static const green = Color(0xFF1F5A3D); // brand, hero cards, primary buttons
  static const greenDark = Color(0xFF143D29);
  static const greenSoft = Color(0xFFEEF5F0); // tinted boxes
  static const saffron = Color(0xFFC0621A); // the Scan button (white text passes 3:1 at 18+ bold)
  static const gold = Color(0xFFF2B544); // the ring on the hero card
  static const ground = Color(0xFFF6F3EC); // page background
  static const card = Colors.white;
  static const line = Color(0xFFE4DFD3);
  static const ink = Color(0xFF1B2A22); // main text
  static const muted = Color(0xFF3D5246); // secondary text (passes 4.5:1 on the ground)
  static const amberSoft = Color(0xFFFFF4DC); // "check this" and notices
  static const amberInk = Color(0xFF5A3D00);
  static const amberEdge = Color(0xFFE8C67A);

  // Verdict and chart colours; each verdict also has an icon and words (section 9).
  static const okBar = Color(0xFF2F8A52);
  static const warnBar = Color(0xFFE2A63B);
  static const badBar = Color(0xFFB3261E);
  static const todayBar = Color(0xFFA9D5B6);
  static const planned = Color(0xFF7FA88E);

  // Carbs, protein, fat: told apart by lightness as well as hue.
  static const carbs = Color(0xFFE2A63B);
  static const protein = Color(0xFF2F8A52);
  static const fat = Color(0xFF3B6FB6);
}

const fontFamily = 'PlusJakartaSans';

/// Large, high-contrast text: at least 16 sp for body text (spec section 9). Urdu keeps the
/// phone's Naskh font with taller lines (D6.4).
ThemeData appTheme({required bool urdu}) {
  final scheme = ColorScheme.fromSeed(
    seedColor: Palette.green,
    primary: Palette.green,
    secondary: Palette.saffron,
    surface: Palette.ground,
  );
  final base = ThemeData(
    colorScheme: scheme,
    useMaterial3: true,
    fontFamily: urdu ? null : fontFamily,
    scaffoldBackgroundColor: Palette.ground,
  );
  final text = base.textTheme.apply(bodyColor: Palette.ink, displayColor: Palette.ink);
  final double? height = urdu ? 1.7 : null;
  return base.copyWith(
    textTheme: text.copyWith(
      bodySmall: text.bodySmall?.copyWith(fontSize: 14, height: height),
      bodyMedium: text.bodyMedium?.copyWith(fontSize: 16, height: height),
      bodyLarge: text.bodyLarge?.copyWith(fontSize: 18, height: height),
      labelLarge: text.labelLarge?.copyWith(fontSize: 16, height: height, fontWeight: FontWeight.w700),
      titleMedium: text.titleMedium?.copyWith(height: height, fontWeight: FontWeight.w700),
      titleLarge: text.titleLarge?.copyWith(height: height, fontWeight: FontWeight.w800),
      headlineSmall: text.headlineSmall?.copyWith(height: height, fontWeight: FontWeight.w800),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Palette.ground,
      foregroundColor: Palette.ink,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: Palette.card,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(48, 52),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(26)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(48, 52),
        foregroundColor: Palette.green,
        side: const BorderSide(color: Palette.green, width: 2),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(26)),
      ),
    ),
    chipTheme: base.chipTheme.copyWith(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: Color(0xFFD9D2C3), width: 2),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: Palette.green, width: 2),
      ),
    ),
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
  );
}

/// A white rounded card with the house padding.
class Panel extends StatelessWidget {
  const Panel({super.key, required this.child, this.color = Palette.card, this.padding});

  final Widget child;
  final Color color;
  final EdgeInsetsGeometry? padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: padding ?? const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(20),
        boxShadow: color == Palette.card
            ? const [BoxShadow(color: Color(0x0F1B2A22), blurRadius: 3, offset: Offset(0, 1))]
            : null,
      ),
      child: child,
    );
  }
}

/// A thin rounded progress bar.
class ThinBar extends StatelessWidget {
  const ThinBar({
    super.key,
    required this.value,
    this.color = Colors.white,
    this.track = const Color(0x2EFFFFFF),
    this.height = 6,
  });

  final double value;
  final Color color;
  final Color track;
  final double height;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(height / 2),
      child: LinearProgressIndicator(
        value: value.clamp(0.0, 1.0),
        minHeight: height,
        color: color,
        backgroundColor: track,
      ),
    );
  }
}
