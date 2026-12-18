"""Fixed value sets shared by models, the importer and the API."""

LANGUAGES = ("en", "ur", "ur_roman")

# Section 5 categories, plus `extras` (DECISIONS D1.7).
FOOD_CATEGORIES = (
    "breads",
    "rice_dishes",
    "daal_legumes",
    "meat_curries",
    "vegetables",
    "snacks",
    "sweets",
    "drinks",
    "breakfast",
    "fruit",
    "extras",
)

FAT_LEVELS = ("low", "medium", "high")
SEXES = ("male", "female")
ACTIVITY_LEVELS = ("sedentary", "light", "moderate", "active")
DIABETES_TYPES = ("type1", "type2", "prediabetes", "gestational", "other")
GOALS = ("lose", "maintain", "gain")
TARGET_SOURCES = ("calculated", "clinician")
MEAL_TYPES = ("breakfast", "lunch", "dinner", "snack", "suhoor", "iftar", "night_snack")
SCAN_STATUSES = ("pending", "ready", "needs_manual_entry", "failed")
VERDICTS = ("green", "yellow", "red", "none")
SIZE_CONFIDENCES = ("low", "medium", "high")


def sql_in(column: str, values: tuple[str, ...]) -> str:
    """CHECK constraint text: column IN ('a', 'b')."""
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"
