"""Data-access layer. Every database read and stored-procedure call the UI
makes lives here, so SQL is never duplicated across pages.

Rules:
- Money and account status only change through existing stored procedures.
- All values are passed as query parameters (never formatted into SQL).
- Customer functions only touch objects the ledger_customer role may use
  (v_my_* views, BANK, ACCOUNT_TYPE and the customer procedures).
"""
