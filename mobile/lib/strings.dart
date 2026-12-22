import 'dart:convert';

import 'package:flutter/services.dart';

/// UI text in English, Urdu and Roman Urdu, from assets/i18n/*.json (spec section 10).
/// A key missing in the current language falls back to English.
///
/// The getters are generated from en.json by tool/gen_strings.py; add a key to all three
/// files, then run it.
class S {
  S._();

  static const languages = ['en', 'ur', 'ur_roman'];
  static final Map<String, Map<String, String>> _tables = {};
  static String _language = 'en';

  /// Load all three files once at start-up; they ship with the app, so this works offline.
  static Future<void> load(AssetBundle bundle) async {
    for (final lang in languages) {
      final raw = await bundle.loadString('assets/i18n/$lang.json');
      _tables[lang] = (jsonDecode(raw) as Map<String, dynamic>).cast<String, String>();
    }
  }

  /// For tests: use tables read some other way.
  static void useTables(Map<String, Map<String, String>> tables) {
    _tables
      ..clear()
      ..addAll(tables);
  }

  static String get language => _language;

  static void setLanguage(String value) => _language = languages.contains(value) ? value : 'en';

  /// Urdu is written right to left; Roman Urdu and English left to right.
  static bool get isRtl => _language == 'ur';

  static String t(String key) => _tables[_language]?[key] ?? _tables['en']?[key] ?? key;

  static String mealType(String code) => t('meal_$code');

  /// Text with {name} placeholders filled in.
  static String fill(String text, Map<String, Object> values) =>
      values.entries.fold(text, (s, e) => s.replaceAll('{${e.key}}', '${e.value}'));

  // BEGIN GENERATED GETTERS
  static String get appName => t('appName');
  static String get welcomeTitle => t('welcomeTitle');
  static String get welcomeBody => t('welcomeBody');
  static String get chooseLanguage => t('chooseLanguage');
  static String get languageEnglish => t('languageEnglish');
  static String get languageUrdu => t('languageUrdu');
  static String get languageRoman => t('languageRoman');
  static String get privacyTitle => t('privacyTitle');
  static String get privacyBody => t('privacyBody');
  static String get notMedicalAdvice => t('notMedicalAdvice');
  static String get consentCheckbox => t('consentCheckbox');
  static String get emailLabel => t('emailLabel');
  static String get emailHint => t('emailHint');
  static String get sendCode => t('sendCode');
  static String get codeLabel => t('codeLabel');
  static String get codeSentTo => t('codeSentTo');
  static String get signIn => t('signIn');
  static String get resendCode => t('resendCode');
  static String get changeEmail => t('changeEmail');
  static String get profileTitle => t('profileTitle');
  static String get stepAgeSex => t('stepAgeSex');
  static String get stepBody => t('stepBody');
  static String get stepActivity => t('stepActivity');
  static String get stepDiabetes => t('stepDiabetes');
  static String get birthYear => t('birthYear');
  static String get male => t('male');
  static String get female => t('female');
  static String get pregnant => t('pregnant');
  static String get heightCm => t('heightCm');
  static String get weightKg => t('weightKg');
  static String get activitySedentary => t('activitySedentary');
  static String get activityLight => t('activityLight');
  static String get activityModerate => t('activityModerate');
  static String get activityActive => t('activityActive');
  static String get diabetesType1 => t('diabetesType1');
  static String get diabetesType2 => t('diabetesType2');
  static String get diabetesPre => t('diabetesPre');
  static String get diabetesGestational => t('diabetesGestational');
  static String get diabetesOther => t('diabetesOther');
  static String get usesInsulin => t('usesInsulin');
  static String get goalLose => t('goalLose');
  static String get goalMaintain => t('goalMaintain');
  static String get goalGain => t('goalGain');
  static String get next => t('next');
  static String get back => t('back');
  static String get save => t('save');
  static String get yourDailyTargets => t('yourDailyTargets');
  static String get kcalPerDay => t('kcalPerDay');
  static String get carbsPerDay => t('carbsPerDay');
  static String get sugarPerDay => t('sugarPerDay');
  static String get editWithClinician => t('editWithClinician');
  static String get clinicianTitle => t('clinicianTitle');
  static String get clinicianHelp => t('clinicianHelp');
  static String get kcalDay => t('kcalDay');
  static String get carbsDay => t('carbsDay');
  static String get sugarDay => t('sugarDay');
  static String get carbsMealMax => t('carbsMealMax');
  static String get start => t('start');
  static String get checkValues => t('checkValues');
  static String get kcalLeft => t('kcalLeft');
  static String get kcalOver => t('kcalOver');
  static String get carbs => t('carbs');
  static String get sugar => t('sugar');
  static String get todaysMeals => t('todaysMeals');
  static String get noMealsYet => t('noMealsYet');
  static String get scanMeal => t('scanMeal');
  static String get addWithoutPhoto => t('addWithoutPhoto');
  static String get diary => t('diary');
  static String get signOut => t('signOut');
  static String get cameraTitle => t('cameraTitle');
  static String get tipWholePlate => t('tipWholePlate');
  static String get tipLight => t('tipLight');
  static String get tipAbove => t('tipAbove');
  static String get takePhoto => t('takePhoto');
  static String get fromGallery => t('fromGallery');
  static String get analysing => t('analysing');
  static String get stillAnalysing => t('stillAnalysing');
  static String get confirmTitle => t('confirmTitle');
  static String get checkThis => t('checkThis');
  static String get estimated => t('estimated');
  static String get notRecognised => t('notRecognised');
  static String get notFood => t('notFood');
  static String get manualEntry => t('manualEntry');
  static String get addFood => t('addFood');
  static String get getResult => t('getResult');
  static String get grams => t('grams');
  static String get oil => t('oil');
  static String get oilLow => t('oilLow');
  static String get oilMedium => t('oilMedium');
  static String get oilHigh => t('oilHigh');
  static String get removeFood => t('removeFood');
  static String get searchFoods => t('searchFoods');
  static String get searchHint => t('searchHint');
  static String get noFoodsFound => t('noFoodsFound');
  static String get addAtLeastOne => t('addAtLeastOne');
  static String get resultTitle => t('resultTitle');
  static String get saveToDiary => t('saveToDiary');
  static String get saved => t('saved');
  static String get leftToday => t('leftToday');
  static String get tryThis => t('tryThis');
  static String get about => t('about');
  static String get diaryTitle => t('diaryTitle');
  static String get thisWeek => t('thisWeek');
  static String get deleteMealQuestion => t('deleteMealQuestion');
  static String get delete => t('delete');
  static String get cancel => t('cancel');
  static String get noMealsThisWeek => t('noMealsThisWeek');
  static String get networkError => t('networkError');
  static String get tryAgain => t('tryAgain');
  static String get somethingWrong => t('somethingWrong');
  static String get settingsTitle => t('settingsTitle');
  static String get ramadanMode => t('ramadanMode');
  static String get ramadanModeHelp => t('ramadanModeHelp');
  static String get ramadanNote => t('ramadanNote');
  static String get ramadanOfferTitle => t('ramadanOfferTitle');
  static String get ramadanOfferBody => t('ramadanOfferBody');
  static String get turnOn => t('turnOn');
  static String get notNow => t('notNow');
  static String get disclaimerTitle => t('disclaimerTitle');
  static String get disclaimerBody => t('disclaimerBody');
  static String get lowSugarHelp => t('lowSugarHelp');
  static String get savedOffline => t('savedOffline');
  static String get mealSavedOffline => t('mealSavedOffline');
  static String get waitingToSend => t('waitingToSend');
  static String get readyToCheck => t('readyToCheck');
  static String get readyNotice => t('readyNotice');
  static String get open => t('open');
  static String get sendFailed => t('sendFailed');
  static String get offlineSearch => t('offlineSearch');
  static String get queuedTitle => t('queuedTitle');
  static String get signOutQueued => t('signOutQueued');
  static String get offlineBanner => t('offlineBanner');
  static String get analysingQueued => t('analysingQueued');
  static String get deleteQueuedQuestion => t('deleteQueuedQuestion');
  static String get downloadMyData => t('downloadMyData');
  static String get downloadMyDataHelp => t('downloadMyDataHelp');
  static String get deleteAccount => t('deleteAccount');
  static String get deleteAccountQuestion => t('deleteAccountQuestion');
  static String get deleteAccountBody => t('deleteAccountBody');
  static String get accountDeleted => t('accountDeleted');
  static String get wrongResult => t('wrongResult');
  static String get reportTitle => t('reportTitle');
  static String get reportWrongFood => t('reportWrongFood');
  static String get reportWrongAmount => t('reportWrongAmount');
  static String get reportWrongVerdict => t('reportWrongVerdict');
  static String get reportOther => t('reportOther');
  static String get reportComment => t('reportComment');
  static String get reportConsent => t('reportConsent');
  static String get send => t('send');
  static String get reportThanks => t('reportThanks');
  // END GENERATED GETTERS
}
