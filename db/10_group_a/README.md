# Group A: how to use A1's procedures (for A2)

## `sp_post_entries`: the one procedure that moves money

```sql
CALL sp_post_entries(p_txn_type, p_from_account_id, p_to_account_id, p_amount, p_idempotency_key, OUT p_txn_id);
```

| Input | Type | Meaning |
|---|---|---|
| `p_txn_type` | VARCHAR(20) | `DEPOSIT`, `WITHDRAWAL`, `INTRA_TRANSFER`, `INTER_TRANSFER`, `SETTLEMENT`, `REVERSAL` |
| `p_from_account_id` | INT | account that is **debited** (goes down) |
| `p_to_account_id` | INT | account that is **credited** (goes up) |
| `p_amount` | DECIMAL(18,2) | more than 0 |
| `p_idempotency_key` | VARCHAR(100) | unique key for this request |
| `p_txn_id` (OUT) | BIGINT | the new (or old, on retry) `txn_id` |

The 6th parameter (`OUT p_txn_id`) is added to the 5 inputs in Section 8, so your procedure can get the new `txn_id` back.

**What it does for you**

- Saves 1 row in `TRANSACTIONS` + 2 rows in `LEDGER_ENTRY` (D on *from*, C on *to*) and checks debits = credits
- Locks both accounts (smaller id first)
- Blocks if either account is `FROZEN` or `CLOSED`
- Stops a `CUSTOMER` account going below 0 (bank `CASH`/`CLEARING` accounts may go below 0)
- Sets status: `INTER_TRANSFER` → `PENDING`, all other types → `POSTED`
- Updates `ACCOUNT.balance` for both accounts
- Same key + same details again → returns the old `txn_id`, posts nothing. Same key + different details → error

**What you must do**

- Call it **between `START TRANSACTION` and `COMMIT`**. It does not commit by itself, so your checks and the posting succeed or fail together. On any error it rolls back and raises the error.
- Add an exit handler in your procedure:
  ```sql
  DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
  ```
- If you lock accounts yourself before calling it (for example in `sp_withdraw`), lock the **smaller `account_id` first**, so we never deadlock.
- In `sp_withdraw`, check the idempotency key **before** the balance and daily-limit checks. Otherwise a retry of a withdrawal that already succeeded could fail with "not enough money" instead of returning the old result.

## `fn_bank_account(bank_id, kind)`

Returns the bank's own `CASH` or `CLEARING` account id (or NULL).

```sql
SET v_cash = fn_bank_account(v_bank_id, 'CASH');
```

## Which accounts go where

| Procedure | from (debit) | to (credit) | type |
|---|---|---|---|
| `sp_deposit` | bank `CASH` | customer | `DEPOSIT` |
| `sp_withdraw` | customer | bank `CASH` | `WITHDRAWAL` |
| `sp_transfer_intra` | customer | customer (same bank) | `INTRA_TRANSFER` |
| `sp_transfer_inter` | customer | sender's bank `CLEARING` | `INTER_TRANSFER` (stays `PENDING`) |
| `sp_run_settlement` (1 per bank pair) | source bank `CLEARING` | destination bank `CLEARING` | `SETTLEMENT` |
| `sp_run_settlement` (1 per transfer) | destination bank `CLEARING` | receiver's account | `SETTLEMENT` (key `CREDIT-<txn_id>`) |
| `sp_fail_transfer` | sender's bank `CLEARING` | customer (refund) | `REVERSAL` |

**Team decision (A1 + A2):** settlement also credits the receiver. When Ali (bank 1) sends 500 to Sara (bank 2), Sara's balance goes up by 500 when `sp_run_settlement` runs. If the receiver's account number doesn't exist at the destination bank, or isn't an `ACTIVE` customer account, that transfer is **not** settled. It stays `PENDING` and `sp_run_settlement` lists it in its second result, so it can be refunded with `sp_fail_transfer`.

## Example: `sp_deposit`

```sql
CREATE PROCEDURE sp_deposit(IN p_account_id INT, IN p_amount DECIMAL(18,2), IN p_key VARCHAR(100))
BEGIN
    DECLARE v_bank_id INT;
    DECLARE v_txn_id  BIGINT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    SELECT bank_id INTO v_bank_id FROM ACCOUNT WHERE account_id = p_account_id;

    START TRANSACTION;
    CALL sp_post_entries('DEPOSIT', fn_bank_account(v_bank_id, 'CASH'), p_account_id, p_amount, p_key, v_txn_id);
    COMMIT;

    SELECT v_txn_id AS txn_id;
END
```

## Notes for `sp_transfer_inter` and `sp_fail_transfer`

- `sp_transfer_inter`: in one transaction, call `sp_post_entries('INTER_TRANSFER', sender, fn_bank_account(sender_bank, 'CLEARING'), ...)` and then insert the `INTERBANK_TRANSFER` row (`txn_id`, `source_bank_id`, `dest_bank_id`, `dest_account_number`). The status is `PENDING` automatically. Refuse if `dest_bank_id` is the sender's own bank. It's also a good idea to refuse straight away if `dest_acc_no` is not an `ACTIVE` customer account at `dest_bank_id`, so the customer gets the error immediately instead of waiting for settlement.
- `sp_fail_transfer`: lock the transaction row with `SELECT ... FOR UPDATE` and only continue if it is still `PENDING`. That way it can never run on a transfer that `sp_run_settlement` is settling at the same moment.
- `sp_transfer_intra` and `sp_run_settlement` have their own `START TRANSACTION`/`COMMIT`. Don't call them inside another open transaction (for example from the scheduled-payment event); MySQL would commit your open transaction early.

## Table suggestions (for whoever writes the Group A tables)

- `TRANSACTIONS`: add `INDEX (txn_type, status)` so settlement finds `PENDING` transfers fast and locks fewer rows.
- `LEDGER_ENTRY`: add `INDEX (account_id, posted_at)`; history, statements and balance-at-date all search by these.
