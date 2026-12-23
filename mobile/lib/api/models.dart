// Data from the DesiPlate API (see openapi.yaml at the repository root).

double _d(Object? v) => (v as num).toDouble();
int _i(Object? v) => (v as num).round();
int? _iOrNull(Object? v) => v == null ? null : (v as num).round();
List<Map<String, dynamic>> _list(Object? v) =>
    (v as List? ?? const []).cast<Map<String, dynamic>>();

class Portion {
  const Portion({
    required this.unit,
    required this.label,
    required this.grams,
    required this.isDefault,
  });

  final String unit;
  final String label;
  final double grams;
  final bool isDefault;

  factory Portion.fromJson(Map<String, dynamic> j) => Portion(
        unit: j['unit'] as String,
        label: j['label'] as String,
        grams: _d(j['grams']),
        isDefault: j['is_default'] as bool,
      );
}

class Food {
  const Food({
    required this.code,
    required this.name,
    required this.category,
    required this.verified,
    required this.isFallback,
    required this.fatAdjustable,
    required this.kcalPer100,
    required this.carbsPer100,
    required this.portions,
    this.sugarPer100 = 0,
    this.proteinPer100 = 0,
    this.fatPer100 = 0,
    this.fiberPer100 = 0,
    this.isMine = false,
  });

  final String code;
  final String name;
  final String category;
  final bool verified;
  final bool isFallback;
  final bool fatAdjustable;
  final double kcalPer100;
  final double carbsPer100;
  final List<Portion> portions;
  final double sugarPer100;
  final double proteinPer100;
  final double fatPer100;
  final double fiberPer100;

  /// One of "My foods": the user typed it in with their own values (D9.1).
  final bool isMine;

  Portion get defaultPortion => portions.firstWhere((p) => p.isDefault, orElse: () => portions.first);

  factory Food.fromJson(Map<String, dynamic> j) {
    final per100 = j['per_100g'] as Map<String, dynamic>;
    return Food(
      code: j['code'] as String,
      name: j['name'] as String,
      category: j['category'] as String,
      verified: j['verified'] as bool,
      isFallback: j['is_fallback'] as bool,
      fatAdjustable: j['fat_adjustable'] as bool,
      kcalPer100: _d(per100['kcal']),
      carbsPer100: _d(per100['carbs_g']),
      portions: _list(j['portions']).map(Portion.fromJson).toList(),
      sugarPer100: _d(per100['sugar_g'] ?? 0),
      proteinPer100: _d(per100['protein_g'] ?? 0),
      fatPer100: _d(per100['fat_g'] ?? 0),
      fiberPer100: _d(per100['fiber_g'] ?? 0),
      isMine: j['is_mine'] as bool? ?? false,
    );
  }
}

class UserInfo {
  const UserInfo({required this.id, required this.email, required this.language});

  final String id;
  final String? email;
  final String language;

  factory UserInfo.fromJson(Map<String, dynamic> j) => UserInfo(
        id: j['id'] as String,
        email: j['email'] as String?,
        language: j['language'] as String,
      );
}

class Profile {
  const Profile({
    required this.birthYear,
    required this.sex,
    required this.heightCm,
    required this.weightKg,
    required this.activityLevel,
    required this.diabetesType,
    required this.goal,
    required this.usesInsulin,
    required this.isPregnant,
  });

  final int birthYear;
  final String sex;
  final double heightCm;
  final double weightKg;
  final String activityLevel;
  final String diabetesType;
  final String goal;
  final bool usesInsulin;
  final bool isPregnant;

  factory Profile.fromJson(Map<String, dynamic> j) => Profile(
        birthYear: _i(j['birth_year']),
        sex: j['sex'] as String,
        heightCm: _d(j['height_cm']),
        weightKg: _d(j['weight_kg']),
        activityLevel: j['activity_level'] as String,
        diabetesType: j['diabetes_type'] as String,
        goal: j['goal'] as String,
        usesInsulin: j['uses_insulin'] as bool,
        isPregnant: j['is_pregnant'] as bool,
      );

  Map<String, dynamic> toJson() => {
        'birth_year': birthYear,
        'sex': sex,
        'height_cm': heightCm,
        'weight_kg': weightKg,
        'activity_level': activityLevel,
        'diabetes_type': diabetesType,
        'goal': goal,
        'uses_insulin': usesInsulin,
        'is_pregnant': isPregnant,
      };
}

class Targets {
  const Targets({
    required this.kcalDay,
    required this.carbsDay,
    required this.sugarDay,
    required this.floorApplied,
    required this.source,
  });

  final int kcalDay;
  final int carbsDay;
  final int sugarDay;
  final bool floorApplied;
  final String source;

  factory Targets.fromJson(Map<String, dynamic> j) => Targets(
        kcalDay: _i(j['kcal_day']),
        carbsDay: _i(j['carbs_g_day']),
        sugarDay: _i(j['sugar_g_day']),
        floorApplied: j['floor_applied'] as bool,
        source: j['source'] as String,
      );
}

/// Language-independent switches (D6.6).
class Settings {
  const Settings({
    required this.ramadanMode,
    required this.isRamadan,
    required this.ramadanPromptDue,
    this.caloriePeriod = 'day',
  });

  final bool ramadanMode;
  final bool isRamadan;
  final bool ramadanPromptDue; // offer Ramadan mode once this year

  /// The dashboard counts calories per "day" or per "week", Monday to Sunday (D9.4).
  final String caloriePeriod;

  bool get weekly => caloriePeriod == 'week';

  static const off = Settings(ramadanMode: false, isRamadan: false, ramadanPromptDue: false);

  factory Settings.fromJson(Map<String, dynamic> j) => Settings(
        ramadanMode: j['ramadan_mode'] as bool,
        isRamadan: j['is_ramadan'] as bool,
        ramadanPromptDue: j['ramadan_prompt_due'] as bool,
        caloriePeriod: j['calorie_period'] as String? ?? 'day',
      );
}

/// A meal's share of the day's targets (from /me).
class MealBudget {
  const MealBudget({required this.mealType, required this.kcal, required this.carbs});

  final String mealType;
  final int kcal;
  final int carbs;

  factory MealBudget.fromJson(Map<String, dynamic> j) => MealBudget(
        mealType: j['meal_type'] as String,
        kcal: _i(j['kcal']),
        carbs: _i(j['carbs_g']),
      );
}

class Me {
  const Me({
    required this.user,
    this.settings = Settings.off,
    required this.profile,
    required this.eligible,
    required this.eligibilityReason,
    required this.eligibilityMessage,
    required this.targets,
    required this.warnings,
    this.mealBudgets = const [],
  });

  final UserInfo user;
  final Settings settings;
  final Profile? profile;
  final bool eligible;
  final String? eligibilityReason;
  final String? eligibilityMessage;
  final Targets? targets;
  final List<String> warnings;
  final List<MealBudget> mealBudgets;

  bool get hasProfile => profile != null;

  MealBudget? budgetFor(String mealType) =>
      mealBudgets.where((b) => b.mealType == mealType).firstOrNull;

  /// Meal slots for the camera and manual entry.
  List<String> get mealTypes => settings.ramadanMode
      ? const ['suhoor', 'iftar', 'night_snack']
      : const ['breakfast', 'lunch', 'dinner', 'snack'];

  factory Me.fromJson(Map<String, dynamic> j) {
    final eligibility = j['eligibility'] as Map<String, dynamic>;
    return Me(
      user: UserInfo.fromJson(j['user'] as Map<String, dynamic>),
      settings: j['settings'] == null
          ? Settings.off
          : Settings.fromJson(j['settings'] as Map<String, dynamic>),
      profile: j['profile'] == null ? null : Profile.fromJson(j['profile'] as Map<String, dynamic>),
      eligible: eligibility['eligible'] as bool,
      eligibilityReason: eligibility['reason'] as String?,
      eligibilityMessage: eligibility['message'] as String?,
      targets: j['targets'] == null ? null : Targets.fromJson(j['targets'] as Map<String, dynamic>),
      warnings: _list(j['warnings']).map((w) => w['message'] as String).toList(),
      mealBudgets: _list(j['meal_budgets']).map(MealBudget.fromJson).toList(),
    );
  }
}

class ScanItem {
  const ScanItem({
    required this.id,
    required this.food,
    required this.grams,
    required this.portionUnit,
    required this.portionCount,
    required this.fatLevel,
    required this.flagged,
    required this.isUnknown,
  });

  final String id;
  final Food food;
  final double grams;
  final String? portionUnit;
  final double? portionCount;
  final String? fatLevel;
  final bool flagged;
  final bool isUnknown;

  factory ScanItem.fromJson(Map<String, dynamic> j) => ScanItem(
        id: j['id'] as String,
        food: Food.fromJson(j['food'] as Map<String, dynamic>),
        grams: _d(j['grams']),
        portionUnit: j['portion_unit'] as String?,
        portionCount: j['portion_count'] == null ? null : _d(j['portion_count']),
        fatLevel: j['fat_level'] as String?,
        flagged: j['flagged'] as bool,
        isUnknown: j['is_unknown'] as bool,
      );
}

class Scan {
  const Scan({
    required this.id,
    required this.status,
    required this.mealType,
    required this.notFood,
    required this.items,
  });

  final String id;
  final String status; // pending | ready | needs_manual_entry | failed
  final String mealType;
  final bool notFood;
  final List<ScanItem> items;

  bool get isPending => status == 'pending';

  factory Scan.fromJson(Map<String, dynamic> j) => Scan(
        id: j['id'] as String,
        status: j['status'] as String,
        mealType: j['meal_type'] as String,
        notFood: j['not_food'] as bool,
        items: _list(j['items']).map(ScanItem.fromJson).toList(),
      );
}

class Verdict {
  const Verdict({
    required this.code,
    required this.label,
    required this.reasons,
    required this.swap,
    required this.notes,
    required this.noteCodes,
    required this.isEstimate,
    required this.kcalRange,
    required this.carbsRange,
  });

  final String code; // green | yellow | red | none
  final String label;
  final List<String> reasons;
  final String? swap;
  final List<String> notes; // worded; the last one is always the footer
  final List<String> noteCodes; // estimate, insulin, hypo_help, not_eligible, footer
  final bool isEstimate;
  final List<int>? kcalRange;
  final List<int>? carbsRange;

  factory Verdict.fromJson(Map<String, dynamic> j) => Verdict(
        code: j['code'] as String,
        label: j['label'] as String,
        reasons: (j['reasons'] as List).cast<String>(),
        swap: j['swap'] as String?,
        notes: (j['notes'] as List).cast<String>(),
        noteCodes: (j['note_codes'] as List).cast<String>(),
        isEstimate: j['is_estimate'] as bool,
        kcalRange: (j['kcal_range'] as List?)?.map(_i).toList(),
        carbsRange: (j['carbs_range'] as List?)?.map(_i).toList(),
      );
}

class MealItem {
  const MealItem({
    required this.name,
    required this.grams,
    required this.kcal,
    required this.verified,
    this.category = '',
    this.carbs = 0,
    this.sugar = 0,
    this.protein = 0,
    this.fat = 0,
    this.fiber = 0,
    this.isMine = false,
  });

  final String name;
  final double grams;
  final int kcal;
  final bool verified;
  final String category;
  final double carbs;
  final double sugar;
  final double protein;
  final double fat;
  final double fiber;
  final bool isMine; // the user's own food and values (D9.1)

  factory MealItem.fromJson(Map<String, dynamic> j) => MealItem(
        name: j['name'] as String,
        grams: _d(j['grams']),
        kcal: _i(j['kcal']),
        verified: j['verified'] as bool,
        category: j['category'] as String? ?? '',
        carbs: _d(j['carbs_g'] ?? 0),
        sugar: _d(j['sugar_g'] ?? 0),
        protein: _d(j['protein_g'] ?? 0),
        fat: _d(j['fat_g'] ?? 0),
        fiber: _d(j['fiber_g'] ?? 0),
        isMine: j['is_mine'] as bool? ?? false,
      );
}

class Meal {
  const Meal({
    required this.id,
    required this.saved,
    required this.mealType,
    required this.loggedOn,
    required this.items,
    required this.kcal,
    required this.carbs,
    required this.sugar,
    required this.verdict,
    required this.kcalLeft,
    required this.carbsLeft,
    required this.hasEstimatedFoods,
    this.protein = 0,
    this.fat = 0,
    this.fiber = 0,
    this.sodium = 0,
    this.budgetKcal,
    this.budgetCarbs,
  });

  final String? id;
  final bool saved;
  final String mealType;
  final String loggedOn;
  final List<MealItem> items;
  final int kcal;
  final double carbs;
  final double sugar;
  final Verdict verdict;
  final int? kcalLeft;
  final int? carbsLeft;
  final bool hasEstimatedFoods;
  final double protein;
  final double fat;
  final double fiber;
  final int sodium;

  /// This meal's share of the day (null when the user gets no verdicts).
  final int? budgetKcal;
  final int? budgetCarbs;

  factory Meal.fromJson(Map<String, dynamic> j) {
    final totals = j['totals'] as Map<String, dynamic>;
    final day = j['day'] as Map<String, dynamic>;
    final budget = j['budget'] as Map<String, dynamic>?;
    return Meal(
      id: j['id'] as String?,
      saved: j['saved'] as bool,
      mealType: j['meal_type'] as String,
      loggedOn: j['logged_on'] as String,
      items: _list(j['items']).map(MealItem.fromJson).toList(),
      kcal: _i(totals['kcal']),
      carbs: _d(totals['carbs_g']),
      sugar: _d(totals['sugar_g']),
      verdict: Verdict.fromJson(j['verdict'] as Map<String, dynamic>),
      kcalLeft: _iOrNull(day['kcal_left']),
      carbsLeft: _iOrNull(day['carbs_left']),
      hasEstimatedFoods: j['has_estimated_foods'] as bool,
      protein: _d(totals['protein_g'] ?? 0),
      fat: _d(totals['fat_g'] ?? 0),
      fiber: _d(totals['fiber_g'] ?? 0),
      sodium: _i(totals['sodium_mg'] ?? 0),
      budgetKcal: budget == null ? null : _i(budget['kcal']),
      budgetCarbs: budget == null ? null : _i(budget['carbs_g']),
    );
  }
}

class DaySummary {
  const DaySummary({
    required this.date,
    required this.kcal,
    required this.carbs,
    required this.sugar,
    required this.mealsCount,
    required this.green,
    required this.yellow,
    required this.red,
    required this.kcalTarget,
    required this.carbsTarget,
    required this.sugarTarget,
    required this.meals,
  });

  final String date;
  final int kcal;
  final int carbs;
  final int sugar;
  final int mealsCount;
  final int green;
  final int yellow;
  final int red;
  final int? kcalTarget;
  final int? carbsTarget;
  final int? sugarTarget;
  final List<Meal> meals;

  factory DaySummary.fromJson(Map<String, dynamic> j) => DaySummary(
        date: j['date'] as String,
        kcal: _i(j['kcal']),
        carbs: _i(j['carbs_g']),
        sugar: _i(j['sugar_g']),
        mealsCount: _i(j['meals_count']),
        green: _i(j['green_count']),
        yellow: _i(j['yellow_count']),
        red: _i(j['red_count']),
        kcalTarget: _iOrNull(j['kcal_target']),
        carbsTarget: _iOrNull(j['carbs_target']),
        sugarTarget: _iOrNull(j['sugar_target']),
        meals: _list(j['meals']).map(Meal.fromJson).toList(),
      );
}
