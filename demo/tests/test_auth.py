"""Signing in: right and wrong passwords, the wait after wrong tries, and signing out."""
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parent.parent))
import auth


@pytest.fixture(autouse=True)
def nobody_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "USERS", tmp_path / "users.json")
    monkeypatch.setattr(auth, "SCRAMBLE_ROUNDS", 1000)  # the real number would make the tests slow
    auth.signed_in.clear()
    auth.wrong_tries.clear()


def test_right_password_gives_the_name():
    auth.add_user("Asha Rao", "Asha@Example.com", "blue sky 42")
    assert auth.check("asha@example.com", "blue sky 42") == "Asha Rao"
    assert auth.check(" ASHA@example.com ", "blue sky 42") == "Asha Rao"


def test_wrong_password_and_unknown_email_are_refused():
    auth.add_user("Asha Rao", "asha@example.com", "blue sky 42")
    assert auth.check("asha@example.com", "blue sky 43") is None
    assert auth.check("nobody@example.com", "blue sky 42") is None
    assert auth.check("nobody@example.com", "") is None


def test_the_password_itself_is_not_saved():
    auth.add_user("Asha Rao", "asha@example.com", "blue sky 42")
    assert "blue sky 42" not in auth.USERS.read_text()
    assert auth.USERS.stat().st_mode & 0o777 == 0o600


def test_too_many_wrong_tries_must_wait(monkeypatch):
    auth.add_user("Asha Rao", "asha@example.com", "blue sky 42")
    for _ in range(auth.WRONG_TRIES):
        assert not auth.must_wait()
        auth.check("asha@example.com", "guess")
    assert auth.must_wait()

    later = auth.time.time() + auth.WAIT_SECONDS + 1
    monkeypatch.setattr(auth.time, "time", lambda: later)
    assert not auth.must_wait()


def test_signing_in_and_out(monkeypatch):
    cookie = auth.sign_in("Asha@Example.com", "Asha Rao")
    assert auth.who(cookie) == {"email": "asha@example.com", "name": "Asha Rao"}
    assert auth.who("made up") is None
    assert auth.who(None) is None

    auth.sign_out(cookie)
    assert auth.who(cookie) is None

    old = auth.sign_in("asha@example.com", "Asha Rao")
    later = auth.time.time() + auth.SIGNED_IN_HOURS * 3600 + 1
    monkeypatch.setattr(auth.time, "time", lambda: later)
    assert auth.who(old) is None
