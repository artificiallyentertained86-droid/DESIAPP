"""Regenerate the getters in lib/strings.dart from assets/i18n/en.json.

Run from mobile/: python3 tool/gen_strings.py. Add a key to all three JSON files first;
backend/tests/test_app_contract.py checks they match.
"""

import json
import pathlib
import re

here = pathlib.Path(__file__).resolve().parent.parent
keys = json.loads((here / "assets/i18n/en.json").read_text(encoding="utf-8"))
getters = "\n".join(
    f"  static String get {k} => t('{k}');" for k in keys if not k.startswith(("meal_", "cat_"))
)
dart = here / "lib/strings.dart"
text = dart.read_text(encoding="utf-8")
start = "  // BEGIN GENERATED GETTERS\n"
end = "  // END GENERATED GETTERS\n"
text = re.sub(re.escape(start) + ".*?" + re.escape(end), start + getters + "\n" + end, text, flags=re.S)
dart.write_text(text, encoding="utf-8")
print(f"{len(keys)} keys")
