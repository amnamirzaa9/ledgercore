from types import SimpleNamespace
from unittest.mock import patch

import pytest

from api import dbx
from api.config import load


class Cursor:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, *_):
        pass


class Connection:
    def cursor(self):
        return Cursor()


def settings(ssl_ca=""):
    return SimpleNamespace(
        host="localhost",
        port=3306,
        database="ledgercore",
        time_zone="+00:00",
        ssl_ca=ssl_ca,
    )


@patch("api.dbx.pymysql.connect", return_value=Connection())
def test_connect_verifies_ca_but_not_hostname_when_ca_is_configured(connect):
    dbx.connect(settings(r"C:\certs\mysql-ca.pem"), "ledger_customer", "secret")

    assert connect.call_args.kwargs["ssl_ca"] == r"C:\certs\mysql-ca.pem"
    assert connect.call_args.kwargs["ssl_verify_cert"] is True
    assert connect.call_args.kwargs["ssl_verify_identity"] is False


@patch("api.dbx.pymysql.connect", return_value=Connection())
def test_connect_keeps_tls_optional_for_local_development(connect):
    dbx.connect(settings(), "ledger_customer", "secret")

    assert "ssl_ca" not in connect.call_args.kwargs


def test_connect_rejects_non_local_connection_without_tls():
    remote = settings()
    remote.host = "db.example.invalid"

    with pytest.raises(RuntimeError, match="LEDGERCORE_DB_SSL_CA"):
        dbx.connect(remote, "ledger_customer", "secret")


def test_config_rejects_remote_host_without_tls(monkeypatch):
    monkeypatch.setattr("api.config._load_dotenv", lambda: None)
    monkeypatch.setenv("LEDGERCORE_DB_CUSTOMER_PASSWORD", "customer-secret")
    monkeypatch.setenv("LEDGERCORE_DB_ADMIN_PASSWORD", "admin-secret")
    monkeypatch.setenv("LEDGERCORE_DB_HOST", "db.example.invalid")
    monkeypatch.delenv("LEDGERCORE_DB_SSL_CA", raising=False)

    with pytest.raises(RuntimeError, match="LEDGERCORE_DB_SSL_CA"):
        load()
