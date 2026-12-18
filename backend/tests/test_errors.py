"""Every error uses {"error": {"code", "message"}} (spec section 8)."""

from fastapi import Query

from app.core.errors import AppError


def _assert_error_shape(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


def test_unknown_route_uses_error_shape(client):
    _assert_error_shape(client.get("/v1/does-not-exist"), 404, "not_found")


def test_wrong_method_uses_error_shape(client):
    _assert_error_shape(client.post("/v1/health"), 405, "method_not_allowed")


def test_validation_error_uses_error_shape(client):
    @client.app.get("/v1/_test/needs-int")
    def needs_int(n: int = Query(...)):
        return {"n": n}

    response = client.get("/v1/_test/needs-int", params={"n": "abc"})
    _assert_error_shape(response, 422, "validation_error")
    assert "n" in response.json()["error"]["message"]


def test_app_error_uses_error_shape(client):
    @client.app.get("/v1/_test/app-error")
    def raises_app_error():
        raise AppError("scan_limit_reached", "Daily scan limit reached", status_code=429)

    _assert_error_shape(client.get("/v1/_test/app-error"), 429, "scan_limit_reached")


def test_unexpected_error_hides_details(client):
    @client.app.get("/v1/_test/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    response = client.get("/v1/_test/boom")
    _assert_error_shape(response, 500, "internal_error")
    assert "secret" not in response.text
