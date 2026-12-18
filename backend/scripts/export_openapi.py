"""Write the API description to openapi.yaml at the repository root (spec section 8).

Usage (from backend/):  python -m scripts.export_openapi          writes the file
                        python -m scripts.export_openapi --check  exits 1 if the file is stale
"""

import sys

import yaml

from app.core.config import REPO_ROOT
from app.main import create_app

OPENAPI_PATH = REPO_ROOT / "openapi.yaml"


def render() -> str:
    spec = create_app().openapi()
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)


def main() -> int:
    content = render()
    if "--check" in sys.argv:
        current = OPENAPI_PATH.read_text(encoding="utf-8") if OPENAPI_PATH.exists() else ""
        if current != content:
            print("openapi.yaml is out of date. Run: python -m scripts.export_openapi")
            return 1
        print("openapi.yaml is current.")
        return 0
    OPENAPI_PATH.write_text(content, encoding="utf-8")
    print(f"Wrote {OPENAPI_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
