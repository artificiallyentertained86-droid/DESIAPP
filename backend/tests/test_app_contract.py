"""Contract between the API and the phone app.

mobile/test/fixtures/*.json are real API responses that the Flutter tests parse with the app's
models. This test fails when a response's shape (its keys and value types) no longer matches
those files. To regenerate them after a deliberate API change:

    EXPORT_APP_FIXTURES=1 python -m pytest tests/test_app_contract.py
"""

import json
import os
import re
from pathlib import Path

import pytest

from app.core.constants import FOOD_CATEGORIES
from tests.test_me import put_profile
from tests.test_scans_api import jpeg, unchanged

MOBILE = Path(__file__).resolve().parents[2] / "mobile"
FIXTURES = MOBILE / "test" / "fixtures"
EXPORT = os.environ.get("EXPORT_APP_FIXTURES") == "1"

# The Docker test image holds only the backend; the contract is checked in the main CI job.
pytestmark = pytest.mark.skipif(
    not FIXTURES.parent.is_dir() and not EXPORT, reason="mobile/ is not in this checkout"
)


def shape(value):
    """Keys and value types, without the values."""
    if isinstance(value, dict):
        return {k: shape(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [shape(value[0])] if value else []
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int | float):
        return "number"
    if value is None:
        return "null"
    return "string"


@pytest.fixture
def responses(api, vision, sender, anon):
    """Real answers from every route the app reads."""
    out = {}
    me = put_profile(api, uses_insulin=True)
    out["me"] = me
    out["food_search"] = api.get("/v1/foods/search", params={"q": "roti", "limit": 2}).json()
    foods = api.get("/v1/foods").json()
    keep = {"roti_wheat", "rice_plain", "chicken_karahi", "chai_sugar", "generic_curry"}
    out["foods"] = foods | {"foods": [f for f in foods["foods"] if f["code"] in keep]}

    scan = api.post(
        "/v1/scans", files={"image": ("m.jpg", jpeg(), "image/jpeg")}, data={"meal_type": "lunch"}
    ).json()
    out["scan"] = scan
    out["meal_preview"] = api.post(
        f"/v1/scans/{scan['id']}/confirm", json={"items": unchanged(scan), "save": False}
    ).json()
    out["meal_saved"] = api.post(
        "/v1/meals/manual",
        json={
            "meal_type": "snack",
            "items": [{"food_code": "lassi_sweet", "portion_unit": "glass"}],
        },
    ).json()
    out["day"] = api.get("/v1/summary/day").json()
    out["week"] = api.get("/v1/summary/week").json()
    out["meals"] = api.get("/v1/meals").json()
    out["error"] = api.get("/v1/scans/00000000-0000-0000-0000-000000000000").json()

    out["me_blocked"] = put_profile(api, sex="female", is_pregnant=True)
    anon.post("/v1/auth/otp/request", json={"email": "contract@example.com"})
    tokens = anon.post(
        "/v1/auth/otp/verify",
        json={"email": "contract@example.com", "code": sender.last_code(), "consent": True},
    ).json()
    out["tokens"] = tokens | {"access_token": "test-access", "refresh_token": "test-refresh"}
    return out


def test_app_fixtures_match_the_api(responses):
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name, body in responses.items():
        path = FIXTURES / f"{name}.json"
        if EXPORT:
            path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            continue
        assert path.exists(), f"missing {path.name}; run with EXPORT_APP_FIXTURES=1"
        stored = json.loads(path.read_text(encoding="utf-8"))
        assert shape(stored) == shape(body), f"{path.name} no longer matches the API"


def test_every_key_the_app_reads_exists():
    """Each key models.dart reads (j['...']) appears somewhere in the fixtures."""
    models = (FIXTURES.parents[1] / "lib" / "api" / "models.dart").read_text(encoding="utf-8")
    import re

    read = set(re.findall(r"\[\s*'([a-z_0-9]+)'\s*\]", models))
    seen: set[str] = set()

    def collect(value):
        if isinstance(value, dict):
            seen.update(value)
            for v in value.values():
                collect(v)
        elif isinstance(value, list):
            for v in value:
                collect(v)

    for path in FIXTURES.glob("*.json"):
        collect(json.loads(path.read_text(encoding="utf-8")))
    assert read - seen == set(), f"models.dart reads keys the API never sends: {read - seen}"


# Text the app's Dart normalize() must turn into exactly what the server's does (offline search).
NORMALIZE_INPUTS = [
    "Chawal", "  Plain   Rice ", "daal", "Channay", "Aloo-Gobi!", "Crème", "BIRYANI",
    "چاول", "چائے", "چاۓ", "كباب", "روٹي", "حلوه", "مُرغ", "روٹی\u200c", "کڑاہی",
    "سادہ چاول", "Chicken Karahi (restaurant)", "dahi bhallay", "roti 2", "", "!!!",
    # Decomposed forms: madda, hamza above, full-width letters, Arabic presentation forms.
    "آلو", "ۓ", "ＲＯＴＩ", "ﺭﻭﭨﯽ", "Çay",
]  # fmt: skip


def test_normalize_cases_for_the_app():
    from app.foods.normalize import normalize

    path = FIXTURES / "normalize_cases.json"
    cases = [{"input": text, "expected": normalize(text)} for text in NORMALIZE_INPUTS]
    if EXPORT:
        path.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return
    assert json.loads(path.read_text(encoding="utf-8")) == cases


def test_app_translations_match_and_strings_dart_is_current():
    """The three UI text files have the same keys and placeholders (D6.2), and every key has
    its getter in lib/strings.dart (regenerate with mobile/tool/gen_strings.py)."""
    if not MOBILE.exists():
        pytest.skip("mobile/ is not in this checkout")
    tables = {
        lang: json.loads((MOBILE / "assets/i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in ("en", "ur", "ur_roman")
    }
    keys = set(tables["en"])
    for lang, table in tables.items():
        assert set(table) == keys, f"{lang}: {set(table) ^ keys}"
        for key, text in table.items():
            assert text.strip(), f"{lang}.{key} is empty"
            assert set(re.findall(r"\{\w+\}", text)) == set(
                re.findall(r"\{\w+\}", tables["en"][key])
            ), f"{lang}.{key} placeholders"
    # Urdu really is in Urdu script (a copy-paste of English would pass the key check).
    arabic = re.compile(r"[\u0600-\u06ff]")
    english_only = [k for k, v in tables["ur"].items() if not arabic.search(v)]
    allowed = {"appName", "emailHint", "languageEnglish", "languageRoman"}
    assert set(english_only) <= allowed, english_only
    dart = (MOBILE / "lib/strings.dart").read_text(encoding="utf-8")
    getters = set(re.findall(r"static String get (\w+) => t\('\1'\);", dart))
    assert getters == {k for k in keys if not k.startswith(("meal_", "cat_"))}
    meal_types = {"breakfast", "lunch", "dinner", "snack", "suhoor", "iftar", "night_snack"}
    assert {f"meal_{m}" for m in meal_types} <= keys
    # Every food group has a name in the app (S.category, M9)
    assert {f"cat_{c}" for c in FOOD_CATEGORIES} <= keys
    pubspec = (MOBILE / "pubspec.yaml").read_text(encoding="utf-8")
    assert "- assets/i18n/" in pubspec and "flutter_localizations" in pubspec
