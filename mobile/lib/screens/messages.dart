import 'package:flutter/material.dart';

import '../api/api_client.dart';
import '../strings.dart';

/// Text for an API error. The server's messages are plain English (section 8).
String errorText(Object error) {
  if (error is ApiException) {
    if (error.isNetwork) return S.networkError;
    if (error.status >= 500) return S.somethingWrong;
    return error.message;
  }
  return S.somethingWrong;
}

void showError(BuildContext context, Object error) {
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(errorText(error))));
}

/// The default meal type for the time of day (DECISIONS D5.7). In Ramadan mode: suhoor
/// before 10:00, iftar until 21:00, then night snack (D6.7).
String mealTypeFor(DateTime now, {bool ramadan = false}) {
  final minutes = now.hour * 60 + now.minute;
  if (ramadan) {
    if (minutes < 10 * 60) return 'suhoor';
    if (minutes < 21 * 60) return 'iftar';
    return 'night_snack';
  }
  if (minutes < 11 * 60) return 'breakfast';
  if (minutes < 16 * 60) return 'lunch';
  if (minutes < 19 * 60) return 'snack';
  return 'dinner';
}

/// Grams without a needless ".0": 80 g, 37.5 g.
String gramsText(double grams) =>
    grams == grams.roundToDouble() ? grams.toStringAsFixed(0) : grams.toStringAsFixed(1);
