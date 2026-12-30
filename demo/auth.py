"""Who may sign in to the dashboard, and who is signed in right now.

The password itself is never saved. users.json keeps a scrambled copy that
cannot be turned back into the password. People stay signed in for 12 hours,
or until the server stops.
"""
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

USERS = Path(__file__).resolve().parent / "users.json"
SCRAMBLE_ROUNDS = 600_000  # slow on purpose, so guessing passwords takes a very long time
SIGNED_IN_HOURS = 12
WRONG_TRIES = 5    # after this many wrong passwords...
WAIT_SECONDS = 60  # ...nobody can try again for this long

signed_in = {}    # cookie value -> {"email", "name", "ends"}
wrong_tries = []  # the time of each recent wrong password


def load_users():
    return json.loads(USERS.read_text()) if USERS.exists() else {}


def scramble(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), SCRAMBLE_ROUNDS).hex()


def add_user(name, email, password):
    users = load_users()
    salt = secrets.token_hex(16)  # random, so the same password never scrambles the same way twice
    users[email.strip().lower()] = {"name": name.strip(), "salt": salt, "password": scramble(password, salt)}

    unfinished = USERS.with_suffix(".partial")
    unfinished.write_text(json.dumps(users, indent=2))
    unfinished.chmod(0o600)  # only this Mac user may read it
    unfinished.rename(USERS)


def must_wait():
    """True after too many wrong passwords in the last minute."""
    now = time.time()
    wrong_tries[:] = [tried for tried in wrong_tries if now - tried < WAIT_SECONDS]
    return len(wrong_tries) >= WRONG_TRIES


def check(email, password):
    """The person's name if the email and password match, else None."""
    user = load_users().get(email.strip().lower())
    # An unknown email is checked against a made-up user, so it takes just as long as a known one.
    salt, saved = (user["salt"], user["password"]) if user else ("00", "")
    if hmac.compare_digest(scramble(password, salt), saved):
        return user["name"]
    wrong_tries.append(time.time())
    return None


def sign_in(email, name):
    """Returns the value to keep in the browser's cookie."""
    cookie = secrets.token_urlsafe(32)
    signed_in[cookie] = {"email": email.strip().lower(), "name": name,
                         "ends": time.time() + SIGNED_IN_HOURS * 3600}
    return cookie


def sign_out(cookie):
    signed_in.pop(cookie, None)


def who(cookie):
    """The signed-in person for this cookie as {"email", "name"}, or None."""
    person = signed_in.get(cookie)
    if person is None:
        return None
    if time.time() > person["ends"]:
        sign_out(cookie)
        return None
    return {"email": person["email"], "name": person["name"]}
