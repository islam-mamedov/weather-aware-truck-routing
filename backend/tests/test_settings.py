import pytest
from django.core.exceptions import ImproperlyConfigured

from config.settings import env_count, env_secret


@pytest.mark.parametrize(("value", "count"), [("1", 1), (" 2 ", 2), ("0", 0), ("", None)])
def test_a_count_is_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, value: str, count: int | None
) -> None:
    monkeypatch.setenv("DJANGO_NUM_PROXIES", value)

    assert env_count("DJANGO_NUM_PROXIES") == count


def test_an_unset_count_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DJANGO_NUM_PROXIES", raising=False)

    assert env_count("DJANGO_NUM_PROXIES") is None


@pytest.mark.parametrize("value", ["one", "-1", "1.5"])
def test_a_count_that_is_not_a_whole_number_stops_the_app_from_starting(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("DJANGO_NUM_PROXIES", value)

    with pytest.raises(ImproperlyConfigured, match="DJANGO_NUM_PROXIES"):
        env_count("DJANGO_NUM_PROXIES")


def test_a_secret_is_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_SECRET_KEY", " set-by-the-host ")

    assert env_secret("DJANGO_SECRET_KEY") == "set-by-the-host"


@pytest.mark.parametrize("value", [None, "", "  "])
def test_a_missing_secret_is_made_fresh_each_time_and_is_long_enough_to_resist_guessing(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    else:
        monkeypatch.setenv("DJANGO_SECRET_KEY", value)

    first, second = env_secret("DJANGO_SECRET_KEY"), env_secret("DJANGO_SECRET_KEY")

    assert first != second
    assert len(first) >= 50
