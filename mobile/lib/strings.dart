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

  /// A food group's name: breads, rice dishes, daal and beans…
  static String category(String code) => t('cat_$code');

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
  static String get greeting => t('greeting');
  static String get menu => t('menu');
  static String get navHome => t('navHome');
  static String get navDiary => t('navDiary');
  static String get navScan => t('navScan');
  static String get navProgress => t('navProgress');
  static String get navMe => t('navMe');
  static String get trackCaloriesBy => t('trackCaloriesBy');
  static String get periodDaily => t('periodDaily');
  static String get periodWeekly => t('periodWeekly');
  static String get todayLabel => t('todayLabel');
  static String get onTrack => t('onTrack');
  static String get overToday => t('overToday');
  static String get eatenToday => t('eatenToday');
  static String get kcalLeftWeek => t('kcalLeftWeek');
  static String get kcalOverWeek => t('kcalOverWeek');
  static String get weekPerDay => t('weekPerDay');
  static String get eatenThisWeek => t('eatenThisWeek');
  static String get carbsLeftToday => t('carbsLeftToday');
  static String get ofGrams => t('ofGrams');
  static String get addedSugar => t('addedSugar');
  static String get todaysShare => t('todaysShare');
  static String get kcalLeftOf => t('kcalLeftOf');
  static String get nextMealBudget => t('nextMealBudget');
  static String get nextMeal => t('nextMeal');
  static String get lessLeftToday => t('lessLeftToday');
  static String get rotiHint => t('rotiHint');
  static String get verdictCounts => t('verdictCounts');
  static String get last7Days => t('last7Days');
  static String get seeProgress => t('seeProgress');
  static String get dayChartNote => t('dayChartNote');
  static String get weekChartNote => t('weekChartNote');
  static String get tipTitle => t('tipTitle');
  static String get tip1 => t('tip1');
  static String get tip2 => t('tip2');
  static String get tip3 => t('tip3');
  static String get tip4 => t('tip4');
  static String get tip5 => t('tip5');
  static String get tip6 => t('tip6');
  static String get progressTitle => t('progressTitle');
  static String get rangeWeek => t('rangeWeek');
  static String get rangeMonth => t('rangeMonth');
  static String get progressEmpty => t('progressEmpty');
  static String get daysOnTarget => t('daysOnTarget');
  static String get streak => t('streak');
  static String get carbsEachDay => t('carbsEachDay');
  static String get targetGrams => t('targetGrams');
  static String get mealsInRange => t('mealsInRange');
  static String get wordGreen => t('wordGreen');
  static String get wordYellow => t('wordYellow');
  static String get wordRed => t('wordRed');
  static String get gramsADay => t('gramsADay');
  static String get kcalADay => t('kcalADay');
  static String get calories => t('calories');
  static String get carbSources => t('carbSources');
  static String get mealToWatch => t('mealToWatch');
  static String get mealTotalSoFar => t('mealTotalSoFar');
  static String get checkHint => t('checkHint');
  static String get changeFood => t('changeFood');
  static String get notSureAbout => t('notSureAbout');
  static String get searchFoodList => t('searchFoodList');
  static String get typeNameAndValues => t('typeNameAndValues');
  static String get typeOwnFood => t('typeOwnFood');
  static String get protein => t('protein');
  static String get fat => t('fat');
  static String get fibre => t('fibre');
  static String get sodium => t('sodium');
  static String get total => t('total');
  static String get food => t('food');
  static String get totalCalories => t('totalCalories');
  static String get ofMealBudget => t('ofMealBudget');
  static String get carbsProteinFat => t('carbsProteinFat');
  static String get shareOfCalories => t('shareOfCalories');
  static String get foodByFood => t('foodByFood');
  static String get valuesNote => t('valuesNote');
  static String get myValuesNote => t('myValuesNote');
  static String get myFoodTag => t('myFoodTag');
  static String get myFoodTitle => t('myFoodTitle');
  static String get close => t('close');
  static String get foodName => t('foodName');
  static String get foodNameHint => t('foodNameHint');
  static String get foodGroup => t('foodGroup');
  static String get foodGroupHelp => t('foodGroupHelp');
  static String get howMany => t('howMany');
  static String get servingName => t('servingName');
  static String get servingHint => t('servingHint');
  static String get weightGrams => t('weightGrams');
  static String get weightHint => t('weightHint');
  static String get valuesForServing => t('valuesForServing');
  static String get valuesHint => t('valuesHint');
  static String get carbsGrams => t('carbsGrams');
  static String get proteinGrams => t('proteinGrams');
  static String get fatGrams => t('fatGrams');
  static String get sugarGrams => t('sugarGrams');
  static String get fiberGrams => t('fiberGrams');
  static String get numberNeeded => t('numberNeeded');
  static String get fieldNeeded => t('fieldNeeded');
  static String get sugarMoreThanCarbs => t('sugarMoreThanCarbs');
  static String get addsUp => t('addsUp');
  static String get doesNotAddUp => t('doesNotAddUp');
  static String get shareWithDietitian => t('shareWithDietitian');
  static String get myFoodPrivacy => t('myFoodPrivacy');
  static String get saveThisFood => t('saveThisFood');
  static String get myFoods => t('myFoods');
  static String get myFoodsHelp => t('myFoodsHelp');
  static String get myFoodsIntro => t('myFoodsIntro');
  static String get noMyFoods => t('noMyFoods');
  static String get addMyFood => t('addMyFood');
  static String get removeMyFoodQuestion => t('removeMyFoodQuestion');
  // END GENERATED GETTERS
}
