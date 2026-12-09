"""Turn MySQL errors into safe JSON (QA UI-10: never show raw server errors)."""
import logging
import secrets

from fastapi import HTTPException

from . import dbx
from .money import AmountError

log = logging.getLogger("ledgercore.api")


class SessionEnded(Exception):
    pass


def translate(error):
    """Return (status, body) for an exception raised while talking to MySQL."""
    if isinstance(error, AmountError):
        return 422, {"code": "invalid", "message": str(error)}
    if isinstance(error, dbx.Error):
        c = dbx.code(error)
        if c == 1644 or (isinstance(c, int) and 45000 <= c < 46000):
            return 422, {"code": "rule", "message": dbx.message(error)}       # written for people by the procedures
        if c in dbx.NO_PERMISSION:
            return 403, {"code": "forbidden", "message": "You don't have permission to do that."}
        if c in dbx.CONNECTION_LOST or c in (1040, 1044, 1045, 1049, 2003, 2005):
            return 503, {"code": "offline", "message": "Can't reach the bank right now. We couldn't confirm the result; check activity before retrying."}
        if c == 1062:
            return 409, {"code": "duplicate", "message": "This was already submitted."}
    ref = "ERR-" + secrets.token_hex(3).upper()
    log.error("unexpected error %s", ref, exc_info=(type(error), error, error.__traceback__))
    return 500, {"code": "server", "message": "Something went wrong. Check activity before retrying.", "ref": ref}


def raise_http(error):
    status, body = translate(error)
    raise HTTPException(status_code=status, detail=body)
