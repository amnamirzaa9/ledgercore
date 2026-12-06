# LedgerCore workflow

## Customer workflows

- Customer accounts and history are visible through `v_my_accounts` and `v_my_ledger`.
- Same-bank transfers post immediately through `sp_transfer_intra`.
- Inter-bank transfers remain PENDING until an admin runs settlement.
- A customer submits a deposit or withdrawal request. Submission creates an auditable PENDING row and does not change balances.
- A customer may freeze their own ACTIVE account.
- A customer may submit an unfreeze request for their own FROZEN account. The account remains FROZEN until admin approval.
- A customer may submit closure for an own zero-balance account with no pending financial activity. Closure remains PENDING until admin approval.
- Customers may cancel only their own PENDING requests.
- A withdrawal request does not reserve funds. Available funds are checked again when an administrator approves the request.

## Admin workflows

- Admins review PENDING deposit, withdrawal, closure, and unfreeze requests.
- Approval is admin-only and records the authenticated admin customer ID.
- Rejection requires a reason and remains auditable.
- Admin cash-desk posting remains the direct posting path for physical-cash operations.
- Admins retain settlement, refund, reconciliation, scheduled-payment, and account-monitoring responsibilities.

## Status transitions

| Object | States |
|---|---|
| Cash/account request | PENDING -> APPROVED or REJECTED; PENDING -> CANCELLED |
| Same-bank transfer | POSTED |
| Inter-bank transfer | PENDING -> SETTLED or REVERSED |
| Account | ACTIVE/FROZEN/CLOSED |

## Security and accounting

- Request ownership and admin approval are checked in stored procedures.
- Customers do not receive direct execute permission for `sp_deposit`, `sp_withdraw`, `sp_review_account_request`, settlement, or reconciliation.
- Repeated request approval is rejected after the request leaves PENDING.
- Cash approval posts only through `sp_post_entries`, keeping debit and credit entries balanced and ledger entries append-only.
- Closure preserves account and ledger history; it changes status instead of deleting records.
- Direct developer/database access is allowed only for exact `root@localhost`, `root@127.0.0.1`, and `ledger_dev@localhost` principals when no application role is present.
- `ledger_customer` and `ledger_admin` application logins receive no automatic developer-level exception.
