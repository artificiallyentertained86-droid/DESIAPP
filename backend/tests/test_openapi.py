"""The committed openapi.yaml must match the code (spec section 8: keep it current)."""

from scripts.export_openapi import OPENAPI_PATH, render


def test_openapi_file_is_current():
    assert OPENAPI_PATH.exists(), "Run: python -m scripts.export_openapi"
    assert OPENAPI_PATH.read_text(encoding="utf-8") == render(), (
        "openapi.yaml is out of date. Run: python -m scripts.export_openapi"
    )


def test_openapi_lists_health_route():
    assert "/v1/health" in render()
