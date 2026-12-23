import 'api/models.dart';

/// The weekly calorie budget, Monday to Sunday (DECISIONS D9.4).
///
/// The week's target is seven times the daily one. Whatever the user has not eaten by the
/// end of yesterday is shared evenly over the days left, today included, so a big Saturday
/// makes each remaining day a little smaller. Carbs stay daily (the clinician's choice) and
/// every meal's verdict is judged on its own, whichever view the user picks.
class WeekPlan {
  const WeekPlan({
    required this.target,
    required this.eaten,
    required this.daysLeft,
    required this.perDay,
    required this.todayEaten,
  });

  /// From the seven days of this week (Monday first) and today's date (YYYY-MM-DD).
  factory WeekPlan.from({
    required int dailyTarget,
    required List<DaySummary> week,
    required String today,
  }) {
    final target = dailyTarget * 7;
    var before = 0;
    var todayEaten = 0;
    var daysLeft = 0;
    for (final day in week) {
      final order = day.date.compareTo(today);
      if (order < 0) {
        before += day.kcal;
      } else {
        daysLeft++;
        if (order == 0) todayEaten = day.kcal;
      }
    }
    if (daysLeft == 0) daysLeft = 1;
    final perDay = ((target - before) / daysLeft).round();
    return WeekPlan(
      target: target,
      eaten: before + todayEaten,
      daysLeft: daysLeft,
      perDay: perDay < 0 ? 0 : perDay,
      todayEaten: todayEaten,
    );
  }

  final int target; // kcal for the whole week
  final int eaten; // kcal eaten so far this week, today included
  final int daysLeft; // today and the days after it, up to Sunday
  final int perDay; // what is left before today, shared over the days left
  final int todayEaten;

  int get left => target - eaten;
  int get todayLeft => perDay - todayEaten;
}

/// The Sunday that ends the week of [day] (YYYY-MM-DD), as YYYY-MM-DD.
String sundayOf(String day) {
  final date = DateTime.parse(day);
  final sunday = date.add(Duration(days: DateTime.sunday - date.weekday));
  return isoDate(sunday);
}

String isoDate(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-'
    '${d.day.toString().padLeft(2, '0')}';
