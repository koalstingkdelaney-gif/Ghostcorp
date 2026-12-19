import pytest

from app.config import load_settings


def test_defaults_remain_free_first_and_disabled(monkeypatch):
    for name in ("AGENCY_SPEND_CAP_USD", "PAYMENTS_MODE", "CALLING_ENABLED",
                 "SMS_ENABLED", "GHOSTCORP_ENV"):
        monkeypatch.delenv(name, raising=False)
    settings = load_settings()
    assert settings.spend_cap_usd == 0
    assert settings.payments_mode == "disabled"
    assert settings.calling_enabled is False
    assert settings.sms_enabled is False


@pytest.mark.parametrize("value", ["-0.01", "nan", "inf", "-inf", "not-a-number"])
def test_rejects_invalid_spend_caps_without_echoing_value(monkeypatch, value):
    monkeypatch.setenv("AGENCY_SPEND_CAP_USD", value)
    with pytest.raises(ValueError, match="finite non-negative"):
        load_settings()


@pytest.mark.parametrize("value", ["", "disabled-now", "production", "true"])
def test_rejects_unknown_payment_modes(monkeypatch, value):
    monkeypatch.setenv("PAYMENTS_MODE", value)
    with pytest.raises(ValueError, match="PAYMENTS_MODE"):
        load_settings()


def test_accepts_supported_payment_modes_without_enabling_them_by_default(monkeypatch):
    for value in ("disabled", "test", "live"):
        monkeypatch.setenv("PAYMENTS_MODE", value)
        assert load_settings().payments_mode == value


def test_production_requires_owner_auth_and_absolute_database_path(monkeypatch):
    monkeypatch.setenv("GHOSTCORP_ENV", "production")
    monkeypatch.setenv("AGENCY_DB_PATH", "data/agency.db")
    with pytest.raises(ValueError, match="production configuration"):
        load_settings()


def test_production_rejects_relative_database_path(monkeypatch):
    monkeypatch.setenv("GHOSTCORP_ENV", "production")
    monkeypatch.setenv("AGENCY_DB_PATH", "data/agency.db")
    for name in ("OWNER_GITHUB_LOGIN", "OWNER_SESSION_SECRET", "GITHUB_OAUTH_CLIENT_ID",
                 "GITHUB_OAUTH_CLIENT_SECRET", "GITHUB_OAUTH_REDIRECT_URI",
                 "GHOSTCORP_SITE_ORIGIN"):
        monkeypatch.setenv(name, "synthetic-test-value")
    with pytest.raises(ValueError, match="absolute persistent-volume"):
        load_settings()


def test_production_accepts_complete_synthetic_configuration(monkeypatch, tmp_path):
    monkeypatch.setenv("GHOSTCORP_ENV", "production")
    monkeypatch.setenv("AGENCY_DB_PATH", str(tmp_path / "agency.db"))
    for name in ("OWNER_GITHUB_LOGIN", "OWNER_SESSION_SECRET", "GITHUB_OAUTH_CLIENT_ID",
                 "GITHUB_OAUTH_CLIENT_SECRET", "GITHUB_OAUTH_REDIRECT_URI",
                 "GHOSTCORP_SITE_ORIGIN"):
        monkeypatch.setenv(name, "synthetic-test-value")
    settings = load_settings()
    assert settings.db_path == str(tmp_path / "agency.db")
    assert settings.payments_mode == "disabled"
