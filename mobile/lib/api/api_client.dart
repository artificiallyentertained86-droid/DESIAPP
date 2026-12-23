import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'models.dart';
import 'token_store.dart';

/// Result of the backend health check.
enum BackendStatus { ok, degraded, unreachable }

/// An error from the API, in its one shape: {"error": {"code", "message"}} (section 8).
class ApiException implements Exception {
  const ApiException(this.status, this.code, this.message);

  /// No answer at all (offline, timeout).
  const ApiException.network() : this(0, 'network', 'network');

  final int status;
  final String code;
  final String message;

  bool get isNetwork => status == 0;

  @override
  String toString() => 'ApiException($status, $code, $message)';
}

/// A food the user types in with values for one serving (D9.1, D9.2).
class MyFoodInput {
  const MyFoodInput({
    required this.name,
    required this.category,
    required this.servingName,
    required this.servingCount,
    required this.grams,
    required this.kcal,
    required this.carbs,
    required this.protein,
    required this.fat,
    this.sugar = 0,
    this.fiber = 0,
    this.shareWithDietitian = false,
  });

  final String name;
  final String category;
  final String servingName;
  final double servingCount;
  final double grams; // weight of servingCount servings together
  final double kcal;
  final double carbs;
  final double protein;
  final double fat;
  final double sugar;
  final double fiber;
  final bool shareWithDietitian;

  /// The calories the carbs, protein, fat and fibre add up to (4, 4, 9 and 2 kcal a gram).
  double get kcalFromParts => 4 * carbs + 4 * protein + 9 * fat + 2 * fiber;

  /// True when the numbers roughly agree, as the food table's import checks (15% or 25 kcal).
  bool get addsUp {
    final gap = (kcalFromParts - kcal).abs();
    return gap <= 25 || gap <= kcal * 0.15;
  }

  Map<String, dynamic> toJson() => {
        'name': name,
        'category': category,
        'serving_name': servingName,
        'serving_count': servingCount,
        'grams': grams,
        'kcal': kcal,
        'carbs_g': carbs,
        'protein_g': protein,
        'fat_g': fat,
        'sugar_g': sugar,
        'fiber_g': fiber,
        'share_with_dietitian': shareWithDietitian,
      };
}

/// A meal item to send to confirm or manual logging.
class ItemInput {
  const ItemInput({
    required this.foodCode,
    this.grams,
    this.portionUnit,
    this.portionCount,
    this.fatLevel,
    this.scanItemId,
  });

  final String foodCode;
  final double? grams;
  final String? portionUnit;
  final double? portionCount;
  final String? fatLevel;
  final String? scanItemId;

  /// Back from [toJson], for meals saved in the offline queue.
  factory ItemInput.fromJson(Map<String, dynamic> j) => ItemInput(
        foodCode: j['food_code'] as String,
        grams: (j['grams'] as num?)?.toDouble(),
        portionUnit: j['portion_unit'] as String?,
        portionCount: (j['portion_count'] as num?)?.toDouble(),
        fatLevel: j['fat_level'] as String?,
        scanItemId: j['scan_item_id'] as String?,
      );

  Map<String, dynamic> toJson() => {
        'food_code': foodCode,
        if (portionUnit != null) ...{'portion_unit': portionUnit, 'portion_count': portionCount},
        if (portionUnit == null) 'grams': grams,
        if (fatLevel != null) 'fat_level': fatLevel,
        if (scanItemId != null) 'scan_item_id': scanItemId,
      };
}

/// The whole food table from `GET /v1/foods` (raw JSON, kept on the phone as it is).
class FoodList {
  const FoodList(this.etag, this.body);

  final String? etag;
  final Map<String, dynamic> body;
}

/// The DesiPlate REST API (`/v1`). The HTTP client and token store are injected for tests.
class ApiClient {
  ApiClient({required this.baseUrl, http.Client? httpClient, TokenStore? tokens})
      : _http = httpClient ?? http.Client(),
        _store = tokens ?? MemoryTokenStore();

  final String baseUrl;
  final http.Client _http;
  final TokenStore _store;
  Tokens? _tokens;
  Future<bool>? _refreshing;

  /// Called when the session ends (refresh failed); the app shows the welcome screen.
  void Function()? onSignedOut;

  static const Duration _timeout = Duration(seconds: 20);
  static const Duration _uploadTimeout = Duration(seconds: 30);

  bool get signedIn => _tokens != null;

  Future<void> loadTokens() async => _tokens = await _store.read();

  // ------------------------------------------------------------------ transport

  Uri _uri(String path, [Map<String, String>? query]) =>
      Uri.parse('$baseUrl/v1$path').replace(queryParameters: query);

  Map<String, String> _headers({bool json = true}) => {
        if (json) 'Content-Type': 'application/json',
        'Accept': 'application/json',
        if (_tokens != null) 'Authorization': 'Bearer ${_tokens!.access}',
      };

  Future<http.Response> _send(
    String method,
    String path, {
    Object? body,
    Map<String, String>? query,
    Map<String, String>? headers,
    bool retried = false,
  }) async {
    final request = http.Request(method, _uri(path, query))
      ..headers.addAll(_headers())
      ..headers.addAll(headers ?? const {});
    if (body != null) request.body = jsonEncode(body);
    final http.Response response;
    try {
      response = await http.Response.fromStream(await _http.send(request).timeout(_timeout));
    } on TimeoutException {
      throw const ApiException.network();
    } on http.ClientException {
      throw const ApiException.network();
    }
    if (response.statusCode == 401 && !retried && _tokens != null) {
      final code = _errorOf(response).code;
      if (code == 'token_expired' && await _refresh()) {
        return _send(method, path, body: body, query: query, headers: headers, retried: true);
      }
    }
    return response;
  }

  ApiException _errorOf(http.Response response) {
    try {
      final error = (jsonDecode(utf8.decode(response.bodyBytes)) as Map)['error'] as Map;
      return ApiException(response.statusCode, error['code'] as String, error['message'] as String);
    } catch (_) {
      return ApiException(response.statusCode, 'http_${response.statusCode}', 'Request failed');
    }
  }

  dynamic _json(http.Response response, {Set<int> ok = const {200}}) {
    if (!ok.contains(response.statusCode)) throw _errorOf(response);
    if (response.bodyBytes.isEmpty) return null;
    return jsonDecode(utf8.decode(response.bodyBytes));
  }

  /// Swap the refresh token for a new pair. Several 401s at once share one refresh.
  Future<bool> _refresh() {
    return _refreshing ??= () async {
      try {
        final response = await _http
            .post(_uri('/auth/refresh'),
                headers: {'Content-Type': 'application/json'},
                body: jsonEncode({'refresh_token': _tokens!.refresh}))
            .timeout(_timeout);
        if (response.statusCode != 200) {
          await _endSession();
          return false;
        }
        await _saveTokens(jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>);
        return true;
      } catch (_) {
        return false; // offline: keep the session, the call fails as a network error
      } finally {
        _refreshing = null;
      }
    }();
  }

  Future<void> _saveTokens(Map<String, dynamic> j) async {
    _tokens = Tokens(access: j['access_token'] as String, refresh: j['refresh_token'] as String);
    await _store.write(_tokens!);
  }

  Future<void> _endSession() async {
    _tokens = null;
    await _store.clear();
    onSignedOut?.call();
  }

  // ------------------------------------------------------------------ health and sign-in

  Future<BackendStatus> health() async {
    try {
      final response = await _http.get(_uri('/health')).timeout(const Duration(seconds: 10));
      if (response.statusCode == 200) {
        final body = jsonDecode(response.body) as Map<String, dynamic>;
        return body['status'] == 'ok' ? BackendStatus.ok : BackendStatus.degraded;
      }
      if (response.statusCode == 503) return BackendStatus.degraded;
      return BackendStatus.unreachable;
    } catch (_) {
      return BackendStatus.unreachable;
    }
  }

  Future<void> requestCode(String email) async {
    _json(await _send('POST', '/auth/otp/request', body: {'email': email}), ok: {204});
  }

  /// Returns true for a new user.
  Future<bool> verifyCode(String email, String code,
      {required bool consent, required String language}) async {
    final j = _json(await _send('POST', '/auth/otp/verify', body: {
      'email': email,
      'code': code,
      'consent': consent,
      'language': language,
    })) as Map<String, dynamic>;
    await _saveTokens(j);
    return j['is_new_user'] as bool;
  }

  Future<void> signOut() async {
    final refresh = _tokens?.refresh;
    if (refresh != null) {
      try {
        await _send('POST', '/auth/logout', body: {'refresh_token': refresh});
      } catch (_) {
        // Signing out locally still works offline.
      }
    }
    await forgetTokens();
  }

  /// Drop the tokens on this phone without asking the server (after the account is deleted).
  Future<void> forgetTokens() async {
    _tokens = null;
    await _store.clear();
  }

  /// Everything the server keeps about the user, as JSON text (`GET /me/export`, D7.2).
  Future<String> exportData() async {
    final response = await _send('GET', '/me/export');
    _json(response); // throws ApiException on errors
    return utf8.decode(response.bodyBytes);
  }

  /// Delete the account and all its data on the server (`DELETE /me`). Cannot be undone.
  Future<void> deleteAccount() async => _json(await _send('DELETE', '/me'), ok: {204});

  // ------------------------------------------------------------------ profile

  /// The last `/me` answer as JSON, kept on the phone so the app can open without internet.
  Map<String, dynamic>? lastMe;

  Me _me(http.Response response) {
    lastMe = _json(response) as Map<String, dynamic>;
    return Me.fromJson(lastMe!);
  }

  Future<Me> me() async => _me(await _send('GET', '/me'));

  /// Language, Ramadan mode (D6.6) and the dashboard's calorie period, "day" or "week" (D9.4).
  /// [dismissRamadanPrompt]: the user said "not now".
  Future<Me> saveSettings({
    String? language,
    bool? ramadanMode,
    bool dismissRamadanPrompt = false,
    String? caloriePeriod,
  }) async =>
      _me(await _send('PUT', '/me/settings', body: {
        if (language != null) 'language': language,
        if (ramadanMode != null) 'ramadan_mode': ramadanMode,
        if (dismissRamadanPrompt) 'dismiss_ramadan_prompt': true,
        if (caloriePeriod != null) 'calorie_period': caloriePeriod,
      }));

  Future<Me> saveProfile(Profile profile, {String? language}) async => _me(
      await _send('PUT', '/me/profile', body: {
        ...profile.toJson(),
        if (language != null) 'language': language,
      }));

  /// Values from the clinician; null values are left as they are, `clear` resets fields.
  Future<Me> saveClinicianTargets(Map<String, num> values, {List<String> clear = const []}) async =>
      _me(await _send('PUT', '/me/targets', body: {...values, 'clear': clear}));

  // ------------------------------------------------------------------ foods

  Future<List<Food>> searchFoods(String query, String lang) async {
    final j = _json(await _send('GET', '/foods/search',
        query: {'q': query, 'lang': lang, 'limit': '20'})) as Map<String, dynamic>;
    return (j['results'] as List).cast<Map<String, dynamic>>().map(Food.fromJson).toList();
  }

  /// The whole food table for offline search, or null when [etag] is still current (304).
  Future<FoodList?> allFoods(String lang, {String? etag}) async {
    final response = await _send('GET', '/foods',
        query: {'lang': lang}, headers: {if (etag != null) 'If-None-Match': '"$etag"'});
    if (response.statusCode == 304) return null;
    final body = _json(response) as Map<String, dynamic>;
    final header = response.headers['etag'];
    return FoodList(header == null ? body['version'] as String? : header.replaceAll('"', ''), body);
  }

  // ------------------------------------------------------------------ My foods (D9.1)

  Future<List<Food>> myFoods(String lang) async {
    final j = _json(await _send('GET', '/me/foods', query: {'lang': lang})) as Map<String, dynamic>;
    return (j['foods'] as List).cast<Map<String, dynamic>>().map(Food.fromJson).toList();
  }

  /// Save a food the user typed in; only they see it. Returns it, ready to add to a meal.
  Future<Food> addMyFood(MyFoodInput food, String lang) async => Food.fromJson(_json(
      await _send('POST', '/me/foods', query: {'lang': lang}, body: food.toJson()),
      ok: {201}) as Map<String, dynamic>);

  Future<void> removeMyFood(String code) async =>
      _json(await _send('DELETE', '/me/foods/$code'), ok: {204});

  /// "Wrong result" (D8.11): the server recomputes what was shown and stores it for review.
  Future<void> reportResult({
    String? scanId,
    required String mealType,
    required List<ItemInput> items,
    required String reason,
    String? comment,
  }) async =>
      _json(
          await _send('POST', '/reports', body: {
            if (scanId != null) 'scan_id': scanId,
            'meal_type': mealType,
            'items': items.map((i) => i.toJson()).toList(),
            'reason': reason,
            if (comment != null) 'comment': comment,
            'consent': true, // the sheet's button only works once the box is ticked
          }),
          ok: {201});

  // ------------------------------------------------------------------ scans

  /// Upload a photo. The scan may come back `pending` (202): poll with [getScan].
  /// [takenAt]: for a photo sent later from the offline queue, so it counts for the right day.
  Future<Scan> uploadScan(Uint8List jpeg, String mealType,
      {DateTime? takenAt, bool retried = false}) async {
    final request = http.MultipartRequest('POST', _uri('/scans'))
      ..headers.addAll(_headers(json: false))
      ..fields['meal_type'] = mealType;
    if (takenAt != null) request.fields['taken_at'] = takenAt.toUtc().toIso8601String();
    request
      ..files.add(http.MultipartFile.fromBytes('image', jpeg, filename: 'meal.jpg'));
    final http.Response response;
    try {
      response = await http.Response.fromStream(await _http.send(request).timeout(_uploadTimeout));
    } on TimeoutException {
      throw const ApiException.network();
    } on http.ClientException {
      throw const ApiException.network();
    }
    if (response.statusCode == 401 && !retried && _errorOf(response).code == 'token_expired') {
      if (await _refresh()) return uploadScan(jpeg, mealType, takenAt: takenAt, retried: true);
    }
    return Scan.fromJson(_json(response, ok: {200, 202}) as Map<String, dynamic>);
  }

  Future<Scan> getScan(String id) async =>
      Scan.fromJson(_json(await _send('GET', '/scans/$id')) as Map<String, dynamic>);

  /// Poll a pending scan until it is ready or [timeout] passes.
  Future<Scan> waitForScan(Scan scan,
      {Duration every = const Duration(seconds: 2),
      Duration timeout = const Duration(seconds: 90)}) async {
    final deadline = DateTime.now().add(timeout);
    var current = scan;
    while (current.isPending && DateTime.now().isBefore(deadline)) {
      await Future<void>.delayed(every);
      current = await getScan(scan.id);
    }
    return current;
  }

  Future<Meal> confirmScan(String scanId, List<ItemInput> items,
          {required bool save, String? mealType}) async =>
      Meal.fromJson(_json(await _send('POST', '/scans/$scanId/confirm', body: {
        'items': items.map((i) => i.toJson()).toList(),
        'save': save,
        if (mealType != null) 'meal_type': mealType,
      })) as Map<String, dynamic>);

  // ------------------------------------------------------------------ meals and diary

  /// [loggedOn]: YYYY-MM-DD, for a meal sent later from the offline queue.
  /// [clientRef]: the queue's own id; sending the same meal twice saves it once (D7.10).
  Future<Meal> logManual(String mealType, List<ItemInput> items,
          {required bool save, String? loggedOn, String? clientRef}) async =>
      Meal.fromJson(_json(await _send('POST', '/meals/manual', body: {
        'meal_type': mealType,
        'items': items.map((i) => i.toJson()).toList(),
        'save': save,
        if (loggedOn != null) 'logged_on': loggedOn,
        if (clientRef != null) 'client_ref': clientRef,
      })) as Map<String, dynamic>);

  /// The diary, newest first. [from] and [to] are YYYY-MM-DD (default: the last 7 days).
  Future<List<Meal>> meals({String? from, String? to}) async {
    final j = _json(await _send('GET', '/meals', query: {
      if (from != null) 'from': from,
      if (to != null) 'to': to,
    })) as Map<String, dynamic>;
    return (j['meals'] as List).cast<Map<String, dynamic>>().map(Meal.fromJson).toList();
  }

  Future<void> deleteMeal(String id) async =>
      _json(await _send('DELETE', '/meals/$id'), ok: {204});

  Future<DaySummary> today() async =>
      DaySummary.fromJson(_json(await _send('GET', '/summary/day')) as Map<String, dynamic>);

  /// Seven days ending [endDate] (YYYY-MM-DD; default today). The weekly dashboard asks for
  /// the week ending this Sunday (D9.4).
  Future<List<DaySummary>> week({String? endDate}) async {
    final j = _json(await _send('GET', '/summary/week',
        query: {if (endDate != null) 'end_date': endDate})) as Map<String, dynamic>;
    return (j['days'] as List).cast<Map<String, dynamic>>().map(DaySummary.fromJson).toList();
  }

  void close() => _http.close();
}
