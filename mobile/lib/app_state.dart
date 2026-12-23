import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/foundation.dart';

import 'api/api_client.dart';
import 'api/models.dart';
import 'offline/food_cache.dart';
import 'offline/offline_queue.dart';
import 'storage/local_files.dart';
import 'strings.dart';

enum Stage { loading, signedOut, needsProfile, ready, offline }

/// What the app knows about the signed-in user. Screens listen to it.
class AppState extends ChangeNotifier {
  /// [autoSync] retries the offline queue every minute; off in tests (no timers left running).
  AppState(this.api, {LocalFiles? files, this.autoSync = false})
      : files = files ?? MemoryFiles() {
    api.onSignedOut = _signedOut;
    foodCache = FoodCache(this.files);
    queue = OfflineQueue(this.files);
  }

  static const _meFile = 'me.json';
  static const _ownerFile = 'owner.txt';

  final ApiClient api;
  final LocalFiles files;
  final bool autoSync;
  late final FoodCache foodCache;
  late final OfflineQueue queue;
  Timer? _timer;
  DateTime? _foodsCheckedAt;

  Stage stage = Stage.loading;
  Me? me;

  /// True while the app runs on the profile saved on the phone because the server can't be reached.
  bool offline = false;

  /// A queued photo has been analysed and waits for the user to check it (D6.11).
  bool readyNotice = false;

  /// Language picked on the welcome screen before sign-in.
  String language = 'en';

  /// Goes up whenever a meal is saved, removed or queued, so home and diary reload.
  int mealsVersion = 0;

  void mealsChanged() {
    mealsVersion++;
    notifyListeners();
  }

  List<String> get mealTypes => me?.mealTypes ?? const ['breakfast', 'lunch', 'dinner', 'snack'];

  Future<void> start() async {
    await api.loadTokens();
    try {
      await queue.load();
      await foodCache.load();
    } catch (_) {
      // Phone storage unreadable: carry on without the cache and queue.
    }
    if (!api.signedIn) {
      _set(Stage.signedOut);
      return;
    }
    await refreshMe();
    if (autoSync) {
      _timer ??= Timer.periodic(const Duration(minutes: 1), (_) => sync());
    }
  }

  Future<void> refreshMe() async {
    try {
      final value = await api.me();
      offline = false;
      await _accept(value);
      unawaited(sync(force: true));
    } on ApiException catch (e) {
      if (e.status == 401) {
        await api.signOut();
        _set(Stage.signedOut);
        return;
      }
      // Offline (or the server is down): open on the profile saved last time, if there is one.
      final saved = await _savedMe();
      if (saved != null && saved.hasProfile) {
        me = saved;
        offline = true;
        language = saved.user.language;
        S.setLanguage(language);
        _set(Stage.ready);
      } else {
        _set(Stage.offline); // shows "try again" instead of a stuck spinner
      }
    }
  }

  Future<Me?> _savedMe() async {
    try {
      final raw = await files.readText(_meFile);
      return raw == null ? null : Me.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } catch (_) {
      return null;
    }
  }

  /// A fresh answer from the server: keep it on the phone too.
  Future<void> _accept(Me value) async {
    // Another person signed in on this phone: the saved data was not theirs.
    final owner = await files.readText(_ownerFile);
    if (owner != null && owner != value.user.id) await _clearLocal();
    await files.writeText(_ownerFile, value.user.id);
    if (api.lastMe != null) await files.writeText(_meFile, jsonEncode(api.lastMe));
    _setMe(value);
  }

  void _setMe(Me value) {
    me = value;
    language = value.user.language;
    S.setLanguage(language);
    _set(value.hasProfile ? Stage.ready : Stage.needsProfile);
  }

  /// After sign-in, profile setup or a settings change.
  void setMe(Me value) {
    offline = false;
    _setMe(value);
    unawaited(_accept(value).catchError((_) {}));
  }

  void setLanguage(String value) {
    if (value == language) return;
    language = value;
    S.setLanguage(value);
    notifyListeners();
  }

  // ------------------------------------------------------------------ settings

  Future<void> saveLanguage(String value) async => setMe(await api.saveSettings(language: value));

  Future<void> setRamadanMode(bool on) async => setMe(await api.saveSettings(ramadanMode: on));

  /// The dashboard counts calories per "day" or per "week" (D9.4). Shown at once; saved on the
  /// server so every phone of this user agrees.
  String get caloriePeriod => _periodShown ?? me?.settings.caloriePeriod ?? 'day';
  String? _periodShown;

  Future<void> setCaloriePeriod(String value) async {
    if (value == caloriePeriod) return;
    final before = _periodShown;
    _periodShown = value;
    notifyListeners();
    try {
      final saved = await api.saveSettings(caloriePeriod: value);
      _periodShown = null;
      setMe(saved);
    } catch (_) {
      _periodShown = before;
      notifyListeners();
      rethrow;
    }
  }

  /// A food the user typed in (D9.1): saved on the server, then the phone's food copy is
  /// refreshed so offline search finds it too.
  Future<Food> addMyFood(MyFoodInput food) async {
    final saved = await api.addMyFood(food, language);
    unawaited(foodCache.refresh(api, language).catchError((_) {}));
    return saved;
  }

  Future<void> removeMyFood(String code) async {
    await api.removeMyFood(code);
    unawaited(foodCache.refresh(api, language).catchError((_) {}));
  }

  /// "Not now" on the once-a-year offer.
  Future<void> dismissRamadanOffer() async =>
      setMe(await api.saveSettings(dismissRamadanPrompt: true));

  // ------------------------------------------------------------------ offline

  /// Send what waits in the queue and refresh the food table. Never throws.
  Future<void> sync({bool force = false}) async {
    if (!api.signedIn) return;
    try {
      final run = await queue.process(api, force: force);
      if (run.nowReady.isNotEmpty) readyNotice = true;
      if (run.changedAnything) mealsChanged();
    } catch (_) {
      // Storage error: try again next time.
    }
    try {
      if (offline) await refreshMe(); // the server may answer again
      // The food table changes rarely: ask at most every 6 hours, or when the language changed.
      final checked = _foodsCheckedAt;
      if (foodCache.isEmpty ||
          foodCache.language != language ||
          checked == null ||
          DateTime.now().difference(checked) > const Duration(hours: 6)) {
        await foodCache.refresh(api, language);
        _foodsCheckedAt = DateTime.now();
      }
    } catch (_) {
      // Still offline.
    }
  }

  Future<void> queueScan(Uint8List jpeg, String mealType) async {
    await queue.addScan(jpeg, mealType);
    mealsChanged();
  }

  Future<void> queueManual(String mealType, List<ItemInput> items, List<String> names) async {
    await queue.addManual(mealType, items, names);
    mealsChanged();
  }

  Future<void> removeQueued(QueuedMeal meal) async {
    await queue.remove(meal);
    mealsChanged();
  }

  void hideReadyNotice() {
    readyNotice = false;
    notifyListeners();
  }

  // ------------------------------------------------------------------ your data

  /// Everything the server keeps about the user, as JSON text (D7.2).
  Future<String> exportData() => api.exportData();

  /// Delete the account on the server, then everything on this phone (D7.1).
  Future<void> deleteAccount() async {
    await api.deleteAccount();
    await api.forgetTokens(); // the server has no session left to sign out of
    await _clearLocal();
    me = null;
    offline = false;
    _set(Stage.signedOut);
  }

  // ------------------------------------------------------------------ sign out

  /// Ends the session and deletes everything kept on the phone, queued meals included.
  Future<void> signOut() async {
    await api.signOut();
    await _clearLocal();
    me = null;
    offline = false;
    _set(Stage.signedOut);
  }

  Future<void> _clearLocal() async {
    await queue.clear();
    await foodCache.clear();
    await files.delete(_meFile);
    await files.delete(_ownerFile);
  }

  /// The session ended on its own (refresh refused). Queued meals stay until another person
  /// signs in on this phone, so the same user loses nothing by signing in again.
  void _signedOut() {
    me = null;
    offline = false;
    _set(Stage.signedOut);
  }

  void _set(Stage value) {
    stage = value;
    notifyListeners();
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }
}
