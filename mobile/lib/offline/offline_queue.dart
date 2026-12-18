import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import '../api/api_client.dart';
import '../api/models.dart';
import '../storage/local_files.dart';

/// waiting: not sent yet. analysing: the photo is sent and the server is still looking.
/// ready: the scan is back and the user should check it. failed: the server refused it.
enum QueueStatus { waiting, analysing, ready, failed }

/// A photo or a manual meal saved on the phone because there was no internet (D6.10).
class QueuedMeal {
  QueuedMeal({
    required this.id,
    required this.kind,
    required this.mealType,
    required this.createdAt,
    required this.loggedOn,
    this.items = const [],
    this.foodNames = const [],
    this.status = QueueStatus.waiting,
    this.attempts = 0,
    this.nextTry,
    this.scanId,
    this.error,
  });

  final String id;
  final String kind; // scan | manual
  final String mealType;
  final DateTime createdAt; // when the photo was taken or the meal was added
  final String loggedOn; // YYYY-MM-DD, the day it counts for
  final List<Map<String, dynamic>> items; // manual meals: the ItemInput JSON
  final List<String> foodNames; // manual meals: shown in the diary while waiting
  QueueStatus status;
  int attempts;
  DateTime? nextTry;
  String? scanId;
  String? error;

  bool get isScan => kind == 'scan';

  Map<String, dynamic> toJson() => {
        'id': id,
        'kind': kind,
        'meal_type': mealType,
        'created_at': createdAt.toUtc().toIso8601String(),
        'logged_on': loggedOn,
        'items': items,
        'food_names': foodNames,
        'status': status.name,
        'attempts': attempts,
        'next_try': nextTry?.toUtc().toIso8601String(),
        'scan_id': scanId,
        'error': error,
      };

  factory QueuedMeal.fromJson(Map<String, dynamic> j) => QueuedMeal(
        id: j['id'] as String,
        kind: j['kind'] as String,
        mealType: j['meal_type'] as String,
        createdAt: DateTime.parse(j['created_at'] as String),
        loggedOn: j['logged_on'] as String,
        items: (j['items'] as List).cast<Map<String, dynamic>>(),
        foodNames: (j['food_names'] as List).cast<String>(),
        status: QueueStatus.values.byName(j['status'] as String),
        attempts: j['attempts'] as int,
        nextTry: j['next_try'] == null ? null : DateTime.parse(j['next_try'] as String),
        scanId: j['scan_id'] as String?,
        error: j['error'] as String?,
      );
}

/// What one [OfflineQueue.process] run did.
class QueueRun {
  QueueRun({this.mealsSaved = 0, List<QueuedMeal>? nowReady}) : nowReady = nowReady ?? [];

  int mealsSaved;
  final List<QueuedMeal> nowReady;

  bool get changedAnything => mealsSaved > 0 || nowReady.isNotEmpty;
}

/// Meals saved on the phone while offline, sent oldest first when the internet is back.
class OfflineQueue {
  OfflineQueue(this._files, {DateTime Function()? clock}) : _now = clock ?? DateTime.now;

  static const _dir = 'queue/';
  static const firstWait = Duration(seconds: 30);
  static const longestWait = Duration(minutes: 15);

  final LocalFiles _files;
  final DateTime Function() _now;
  final List<QueuedMeal> _items = [];
  bool _running = false;

  List<QueuedMeal> get items => List.unmodifiable(_items);
  List<QueuedMeal> get ready => _items.where((i) => i.status == QueueStatus.ready).toList();
  bool get isEmpty => _items.isEmpty;

  Future<void> load() async {
    _items.clear();
    for (final name in await _files.list(_dir)) {
      if (!name.endsWith('.json')) continue;
      try {
        _items.add(QueuedMeal.fromJson(
            jsonDecode((await _files.readText(name))!) as Map<String, dynamic>));
      } catch (_) {
        await _files.delete(name); // damaged entry: drop it rather than block the queue
      }
    }
    // Oldest first; meals saved in the same instant keep the order they were added (by id).
    _items.sort((a, b) {
      final byTime = a.createdAt.compareTo(b.createdAt);
      return byTime != 0 ? byTime : a.id.compareTo(b.id);
    });
  }

  int _sequence = 0;

  /// Time, then a counter, then a random part: ids sort in the order meals were added.
  String _newId() {
    final micros = _now().microsecondsSinceEpoch.toString().padLeft(17, '0');
    final sequence = (_sequence++).toString().padLeft(6, '0');
    return '$micros-$sequence-${Random().nextInt(1 << 32).toRadixString(16)}';
  }

  static String dayOf(DateTime t) => t.toIso8601String().substring(0, 10);

  Future<QueuedMeal> addScan(Uint8List jpeg, String mealType, {DateTime? takenAt}) async {
    final when = takenAt ?? _now();
    final meal = QueuedMeal(
        id: _newId(), kind: 'scan', mealType: mealType, createdAt: when, loggedOn: dayOf(when));
    await _files.writeBytes('$_dir${meal.id}.jpg', jpeg);
    await _save(meal);
    _items.add(meal);
    return meal;
  }

  Future<QueuedMeal> addManual(String mealType, List<ItemInput> items, List<String> foodNames,
      {DateTime? eatenAt}) async {
    final when = eatenAt ?? _now();
    final meal = QueuedMeal(
      id: _newId(),
      kind: 'manual',
      mealType: mealType,
      createdAt: when,
      loggedOn: dayOf(when),
      items: [for (final i in items) i.toJson()],
      foodNames: foodNames,
    );
    await _save(meal);
    _items.add(meal);
    return meal;
  }

  Future<void> _save(QueuedMeal meal) =>
      _files.writeText('$_dir${meal.id}.json', jsonEncode(meal.toJson()));

  Future<void> remove(QueuedMeal meal) async {
    _items.removeWhere((i) => i.id == meal.id);
    await _files.delete('$_dir${meal.id}.json');
    await _files.delete('$_dir${meal.id}.jpg');
  }

  /// Wait 30 s after the first failure, then twice as long each time, at most 15 minutes.
  static Duration waitAfter(int attempts) {
    final seconds = firstWait.inSeconds * pow(2, max(0, attempts - 1));
    return Duration(seconds: min(seconds.toInt(), longestWait.inSeconds));
  }

  /// Send everything that is due. Stops at the first network error: the rest would fail too.
  /// [force] ignores the waiting times (the user pressed "try again", or the app came back).
  Future<QueueRun> process(ApiClient api, {bool force = false}) async {
    final run = QueueRun();
    if (_running) return run;
    _running = true;
    try {
      for (final meal in List.of(_items)) {
        if (meal.status == QueueStatus.ready || meal.status == QueueStatus.failed) continue;
        if (!force && meal.nextTry != null && _now().isBefore(meal.nextTry!)) continue;
        try {
          await _send(api, meal, run);
        } on ApiException catch (e) {
          if (e.isNetwork || e.status == 429 || e.status >= 500) {
            meal.attempts++;
            meal.nextTry = _now().add(waitAfter(meal.attempts));
            await _save(meal);
            if (e.isNetwork) break;
          } else {
            // Refused for good (too old, a food no longer exists): the user decides.
            meal.status = QueueStatus.failed;
            meal.error = e.message;
            await _save(meal);
          }
        }
      }
    } finally {
      _running = false;
    }
    return run;
  }

  Future<void> _send(ApiClient api, QueuedMeal meal, QueueRun run) async {
    if (meal.kind == 'manual') {
      await api.logManual(
        meal.mealType,
        [for (final j in meal.items) ItemInput.fromJson(j)],
        save: true,
        loggedOn: meal.loggedOn,
        clientRef: meal.id, // a repeat after a lost answer is not saved twice
      );
      await remove(meal);
      run.mealsSaved++;
      return;
    }
    Scan scan;
    if (meal.scanId == null) {
      final photo = await _files.readBytes('$_dir${meal.id}.jpg');
      if (photo == null) {
        await remove(meal); // the photo is gone; nothing left to send
        return;
      }
      scan = await api.uploadScan(photo, meal.mealType, takenAt: meal.createdAt);
      meal.scanId = scan.id;
      await _files.delete('$_dir${meal.id}.jpg'); // the server has it now
    } else {
      scan = await api.getScan(meal.scanId!);
    }
    meal.status = scan.isPending ? QueueStatus.analysing : QueueStatus.ready;
    meal.nextTry = scan.isPending ? _now().add(firstWait) : null;
    await _save(meal);
    if (meal.status == QueueStatus.ready) run.nowReady.add(meal);
  }

  Future<void> clear() async {
    _items.clear();
    for (final name in await _files.list(_dir)) {
      await _files.delete(name);
    }
  }
}
