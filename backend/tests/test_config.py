import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_SECRET_KEY, DEFAULT_TPO_PASSWORD, Settings

STRONG = {"secret_key": "a-real-random-secret-value-for-prod", "tpo_password": "Another#Strong9"}


def make(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def test_development_allows_defaults():
    s = make(environment="development", secret_key=DEFAULT_SECRET_KEY, tpo_password=DEFAULT_TPO_PASSWORD)
    assert not s.is_production


@pytest.mark.parametrize("env", ["production", "PROD", " Production "])
def test_production_refuses_default_secret_key(env):
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make(environment=env, secret_key=DEFAULT_SECRET_KEY, tpo_password=STRONG["tpo_password"])


def test_production_refuses_env_example_placeholder():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make(environment="production", secret_key="change-me-to-a-long-random-string", tpo_password=STRONG["tpo_password"])


def test_production_refuses_default_tpo_password():
    with pytest.raises(ValidationError, match="TPO_PASSWORD"):
        make(environment="production", secret_key=STRONG["secret_key"], tpo_password=DEFAULT_TPO_PASSWORD)


def test_production_starts_with_real_secrets():
    assert make(environment="production", **STRONG).is_production


def test_startup_error_does_not_echo_secrets():
    secret = "a-real-random-secret-value-for-prod"
    with pytest.raises(ValidationError) as exc:
        make(environment="production", secret_key=secret, tpo_password=DEFAULT_TPO_PASSWORD)
    assert secret not in str(exc.value)
