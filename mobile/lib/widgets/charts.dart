import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../theme.dart';

/// The ring on the home card: how much of the budget is used.
class BudgetRing extends StatelessWidget {
  const BudgetRing({
    super.key,
    required this.used,
    required this.child,
    this.size = 136,
    this.semanticLabel,
  });

  final double used; // 0 to 1; more than 1 fills the ring
  final Widget child;
  final double size;
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: semanticLabel,
      child: SizedBox(
        width: size,
        height: size,
        child: CustomPaint(
          painter: _RingPainter(used.clamp(0.0, 1.0).toDouble()),
          child: Center(child: child),
        ),
      ),
    );
  }
}

class _RingPainter extends CustomPainter {
  _RingPainter(this.value);

  final double value;

  @override
  void paint(Canvas canvas, Size size) {
    const stroke = 14.0;
    final rect = Offset.zero & size;
    final arc = rect.deflate(stroke / 2);
    final track = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..color = const Color(0x2EFFFFFF);
    canvas.drawArc(arc, 0, 2 * math.pi, false, track);
    if (value <= 0) return;
    final fill = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round
      ..color = Palette.gold;
    canvas.drawArc(arc, -math.pi / 2, 2 * math.pi * value, false, fill);
  }

  @override
  bool shouldRepaint(_RingPainter old) => old.value != value;
}

/// How a day's bar is drawn.
enum BarKind { onTarget, over, today, planned, empty }

class DayBar {
  const DayBar({required this.label, required this.value, required this.kind, this.valueText});

  final String label; // the day's letter
  final double value;
  final BarKind kind;
  final String? valueText; // written inside the bar when there is room
}

/// One bar per day against a dashed target line.
class DayBars extends StatelessWidget {
  const DayBars({
    super.key,
    required this.bars,
    required this.target,
    this.height = 112,
    this.semanticLabel,
  });

  final List<DayBar> bars;
  final double target;
  final double height;
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    final top = [target * 1.15, ...bars.map((b) => b.value)].reduce(math.max);
    double h(double v) => top <= 0 ? 0 : (v / top * height).clamp(0, height).toDouble();
    final lineTop = height - h(target);
    return Semantics(
      label: semanticLabel,
      container: true,
      child: Column(
        children: [
          SizedBox(
            height: height,
            child: Stack(
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    for (final bar in bars)
                      Expanded(
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 3),
                          child: _Bar(bar: bar, height: math.max(h(bar.value), 6.0)),
                        ),
                      ),
                  ],
                ),
                Positioned(
                  left: 0,
                  right: 0,
                  top: lineTop,
                  child: const _DashedLine(color: Palette.saffron),
                ),
              ],
            ),
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              for (final bar in bars)
                Expanded(
                  child: Text(
                    bar.label,
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: 12,
                      color: Palette.muted,
                      fontWeight: bar.kind == BarKind.today ? FontWeight.w800 : FontWeight.w500,
                    ),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _Bar extends StatelessWidget {
  const _Bar({required this.bar, required this.height});

  final DayBar bar;
  final double height;

  @override
  Widget build(BuildContext context) {
    final color = switch (bar.kind) {
      BarKind.onTarget => Palette.okBar,
      BarKind.over => Palette.warnBar,
      BarKind.today => Palette.todayBar,
      BarKind.planned || BarKind.empty => Colors.transparent,
    };
    final dashed = bar.kind == BarKind.planned;
    final ink = bar.kind == BarKind.onTarget ? Colors.white : Palette.ink;
    return Container(
      height: height,
      alignment: Alignment.topCenter,
      padding: const EdgeInsets.only(top: 4),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(8),
        border: dashed
            ? Border.all(color: Palette.planned, width: 2)
            : bar.kind == BarKind.empty
                ? Border.all(color: Palette.line, width: 2)
                : null,
      ),
      child: bar.valueText != null && height > 30
          ? FittedBox(
              child: Text(
                bar.valueText!,
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: ink),
              ),
            )
          : null,
    );
  }
}

class _DashedLine extends StatelessWidget {
  const _DashedLine({required this.color});

  final Color color;

  @override
  Widget build(BuildContext context) {
    return CustomPaint(painter: _DashPainter(color), size: const Size(double.infinity, 2));
  }
}

class _DashPainter extends CustomPainter {
  _DashPainter(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = 2;
    for (var x = 0.0; x < size.width; x += 9) {
      canvas.drawLine(Offset(x, 1), Offset(math.min(x + 5, size.width), 1), paint);
    }
  }

  @override
  bool shouldRepaint(_DashPainter old) => old.color != color;
}

/// Carbs, protein and fat as shares of the meal's calories, in one bar.
class MacroBar extends StatelessWidget {
  const MacroBar({super.key, required this.carbs, required this.protein, required this.fat});

  final double carbs; // grams
  final double protein;
  final double fat;

  @override
  Widget build(BuildContext context) {
    final parts = [
      (carbs * 4, Palette.carbs),
      (protein * 4, Palette.protein),
      (fat * 9, Palette.fat),
    ].where((p) => p.$1 > 0).toList();
    final total = parts.fold<double>(0, (sum, p) => sum + p.$1);
    if (total <= 0) return const SizedBox(height: 16);
    return ClipRRect(
      borderRadius: BorderRadius.circular(8),
      child: SizedBox(
        height: 16,
        child: Row(
          children: [
            for (final (i, (value, color)) in parts.indexed) ...[
              if (i > 0) const SizedBox(width: 3),
              Expanded(flex: math.max(1, (value / total * 1000).round()), child: ColoredBox(color: color)),
            ],
          ],
        ),
      ),
    );
  }
}

/// Share of calories from each part, as whole percentages.
({int carbs, int protein, int fat}) calorieShares(double carbs, double protein, double fat) {
  final c = carbs * 4, p = protein * 4, f = fat * 9;
  final total = c + p + f;
  if (total <= 0) return (carbs: 0, protein: 0, fat: 0);
  return (
    carbs: (c / total * 100).round(),
    protein: (p / total * 100).round(),
    fat: (f / total * 100).round(),
  );
}
