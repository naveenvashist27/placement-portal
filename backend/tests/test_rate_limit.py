import pytest

from app.core.config import get_settings
from app.core.rate_limit import reset_rate_limits


@pytest.fixture()
def limited():
    s = get_settings()
    s.rate_limit_enabled = True
    reset_rate_limits()
    yield
    s.rate_limit_enabled = False
    reset_rate_limits()


def test_login_is_throttled_after_repeated_failures(client, limited):
    body = {"email": "nobody@test.dev", "password": "wrong-password"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429
    r = client.post("/api/auth/login", json=body)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_forgot_password_is_throttled(client, limited):
    codes = [client.post("/api/auth/forgot-password", json={"email": "x@test.dev"}).status_code for _ in range(7)]
    assert codes[:5] == [200] * 5
    assert 429 in codes[5:]


def test_disabled_limiter_never_blocks(client):
    body = {"email": "nobody@test.dev", "password": "wrong-password"}
    assert all(client.post("/api/auth/login", json=body).status_code == 401 for _ in range(15))
