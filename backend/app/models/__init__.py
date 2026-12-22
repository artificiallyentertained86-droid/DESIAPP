"""Import every model so Base.metadata knows all tables (used by Alembic)."""

from app.models.auth import AuditEvent, OtpCode, RefreshToken
from app.models.food import Food, FoodAlias, FoodPortion
from app.models.meal import DailySummary, MealLog, MealLogItem, Scan, ScanItem
from app.models.report import ResultReport
from app.models.user import Profile, Target, User

__all__ = [
    "AuditEvent",
    "OtpCode",
    "RefreshToken",
    "DailySummary",
    "Food",
    "FoodAlias",
    "FoodPortion",
    "MealLog",
    "MealLogItem",
    "Profile",
    "ResultReport",
    "Scan",
    "ScanItem",
    "Target",
    "User",
]
