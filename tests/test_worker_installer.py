import pytest

from scripts.install_ghostcorp_worker import systemd_quote, validate_api_base


def test_api_base_accepts_https_origin():
    assert validate_api_base("https://api.example.test/") == "https://api.example.test"


def test_api_base_allows_only_loopback_http():
    assert validate_api_base("http://127.0.0.1:8000") == "http://127.0.0.1:8000"
    with pytest.raises(ValueError):
        validate_api_base("http://api.example.test")


@pytest.mark.parametrize("value", [
    "https://user:pass@api.example.test",
    "https://api.example.test/path",
    "https://api.example.test?token=secret",
    "https://api.example.test#fragment",
    "http://127.0.0.1:0",
])
def test_api_base_rejects_unsafe_origins(value):
    with pytest.raises(ValueError):
        validate_api_base(value)


def test_systemd_environment_quoting_escapes_quotes_and_backslashes():
    assert systemd_quote('token"with\\slash') == '"token\\\"with\\\\slash"'
    with pytest.raises(ValueError):
        systemd_quote("two\\nlines")
