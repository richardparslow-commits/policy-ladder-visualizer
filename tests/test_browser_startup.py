from unittest.mock import MagicMock

import pytest
from playwright.sync_api import Error

from scripts import browser_checks as checks


@pytest.fixture
def startup(monkeypatch):
    monkeypatch.setenv("APP_URL", "http://127.0.0.1:8501/")
    monkeypatch.setenv("POLL_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("APP_REVISION", "a" * 16)
    clock = [0.0]
    monkeypatch.setattr(checks, "time", MagicMock(monotonic=lambda: clock[0]))
    page = MagicMock()
    page.wait_for_timeout.side_effect = lambda ms: clock.__setitem__(
        0, clock[0] + ms / 1000
    )
    page.get_by_role.return_value.count.return_value = 0
    frame = MagicMock()
    page.frames = [frame]
    frame.locator.return_value.count.return_value = 4
    frame.locator.return_value.get_attribute.return_value = "a" * 16
    return page


@pytest.mark.parametrize(
    "reason", ["net::ERR_CONNECTION_REFUSED", "Could not connect to server"]
)
def test_local_startup_recovers(startup, reason):
    startup.goto.side_effect = [Error(reason), None]
    assert checks.load_app(startup) is startup.frames[0]
    assert startup.goto.call_count == 2


def test_refusal_deadline(startup):
    startup.goto.side_effect = Error("net::ERR_CONNECTION_REFUSED")
    with pytest.raises(checks.CheckError, match="deadline"):
        checks.load_app(startup)
    assert 1 < startup.goto.call_count <= 60


def test_other_errors_propagate(startup):
    startup.goto.side_effect = Error("Target closed")
    with pytest.raises(Error, match="Target closed"):
        checks.load_app(startup)
    assert startup.goto.call_count == 1


def test_remote_refusal_propagates(startup, monkeypatch):
    monkeypatch.delenv("APP_URL")
    startup.goto.side_effect = Error("net::ERR_CONNECTION_REFUSED")
    with pytest.raises(Error, match="ERR_CONNECTION_REFUSED"):
        checks.load_app(startup)
    assert startup.goto.call_count == 1
