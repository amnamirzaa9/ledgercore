import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import dbx, main, sessions
from api.errors import translate


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LEDGERCORE_DB_HOST", "localhost")
    monkeypatch.setenv("LEDGERCORE_DB_NAME", "ledgercore_test")
    monkeypatch.setenv("LEDGERCORE_DB_CUSTOMER_PASSWORD", "test-customer-password")
    monkeypatch.setenv("LEDGERCORE_DB_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setenv("LEDGERCORE_COOKIE_SECURE", "true")
    monkeypatch.setenv("LEDGERCORE_LOGIN_PER_MINUTE", "1000")
    with TestClient(main.app) as test_client:
        yield test_client


def test_invalid_json_shape_uses_api_error_contract(client):
    response = client.post("/api/auth/login", json=[], headers={"X-LedgerCore": "1"})

    assert response.status_code == 422
    assert response.json() == {
        "code": "validation",
        "message": "Invalid request. Check the provided fields.",
    }


def test_auth_fields_reject_non_text_without_database(client):
    response = client.post(
        "/api/auth/login",
        json={"email": [], "password": "valid-looking"},
        headers={"X-LedgerCore": "1"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation"


def test_login_uses_strict_secure_cookie(client, monkeypatch):
    monkeypatch.setattr(
        main.store,
        "sign_in",
        lambda _email, _password: SimpleNamespace(
            sid="opaque-session",
            user={"customer_id": 1, "full_name": "Demo Customer", "role": "CUSTOMER"},
        ),
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "demo@example.invalid", "password": "test-password"},
        headers={"X-LedgerCore": "1"},
    )

    cookie = response.headers["set-cookie"].lower()
    assert response.status_code == 200
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie


def test_wrong_login_credentials_are_unauthorized(client, monkeypatch):
    def reject_login(_email, _password):
        raise dbx.Error(1644, "Wrong email or password")

    monkeypatch.setattr(main.store, "sign_in", reject_login)
    response = client.post(
        "/api/auth/login",
        json={"email": "demo@example.invalid", "password": "wrong"},
        headers={"X-LedgerCore": "1"},
    )

    assert response.status_code == 401
    assert response.json() == {
        "code": "invalid_credentials",
        "message": "Email or password is incorrect.",
    }


def test_login_session_survives_refresh_and_logout_invalidates_it(client, monkeypatch):
    user_session = SimpleNamespace(
        sid="opaque-session",
        user={"customer_id": 17, "full_name": "Demo Customer", "role": "CUSTOMER"},
    )

    class Store:
        s = SimpleNamespace(login_per_minute=1000)

        def __init__(self):
            self.active = {}

        def sign_in(self, _email, _password):
            self.active[user_session.sid] = user_session
            return user_session

        def get(self, sid):
            return self.active.get(sid)

        def end(self, sid):
            self.active.pop(sid, None)

        def close_all(self):
            self.active.clear()

    monkeypatch.setattr(main, "store", Store())
    signed_in = client.post(
        "/api/auth/login",
        json={"email": "demo@example.invalid", "password": "valid-password"},
        headers={"X-LedgerCore": "1"},
    )
    assert signed_in.status_code == 200
    client.cookies.set(main.COOKIE, user_session.sid, path="/")

    assert client.get("/api/session").json() == {"user": user_session.user}
    assert client.post("/api/auth/logout", headers={"X-LedgerCore": "1"}).json() == {"ok": True}
    assert client.get("/api/session").json() == {"user": None}


def test_unknown_api_path_is_json_not_spa(client):
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_run_releases_session_lock_before_ending_lost_connection(monkeypatch):
    sess = SimpleNamespace(sid="lost", conn=object(), lock=threading.Lock())
    ended = []

    class Store:
        def touch(self, _sess):
            pass

        def end(self, sid):
            with sess.lock:
                ended.append(sid)

    monkeypatch.setattr(main, "store", Store())

    def fail(_conn):
        raise dbx.Error(2013, "connection lost")

    with pytest.raises(HTTPException) as error:
        main.run(sess, fail)

    assert error.value.status_code == 401
    assert ended == ["lost"]


def test_call1_rejects_procedure_without_result(monkeypatch):
    monkeypatch.setattr(main.dbx, "call", lambda *_args: [[]])

    with pytest.raises(RuntimeError, match="returned no result row"):
        main.call1(object(), "sp_example")


def test_sign_up_rejects_missing_customer_id(monkeypatch):
    connection = object()
    monkeypatch.setattr(sessions.dbx, "connect", lambda *_args: connection)
    monkeypatch.setattr(sessions.dbx, "call", lambda *_args: [[]])
    monkeypatch.setattr(sessions, "_close", lambda _connection: None)
    store = sessions.SessionStore.__new__(sessions.SessionStore)
    store.s = SimpleNamespace(
        customer_user="ledger_customer",
        customer_password="test-password",
    )

    with pytest.raises(RuntimeError, match="returned no customer id"):
        store.sign_up("Demo Customer", "demo@example.invalid", None, "test-password")


def test_database_credential_failure_is_unavailable():
    status, body = translate(dbx.Error(1045, "access denied"))

    assert status == 503
    assert body["code"] == "offline"
    assert "access denied" not in body["message"].lower()


def test_spa_file_does_not_serve_paths_outside_dist():
    dist = Path(__file__).resolve().parents[1]

    assert main.spa_file(dist, "../outside.txt") == (dist / "index.html").resolve()
    assert main.spa_file(dist, "missing-route") == (dist / "index.html").resolve()
