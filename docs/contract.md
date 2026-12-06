# LedgerCore — Database Procedure Contract

## 1. Purpose

This document defines the agreed stored procedure names, inputs, ownership, and responsibilities for the LedgerCore database system.

All team members must use these procedure names consistently to ensure compatibility between Group A and Group B implementations.

**Database:** MySQL 8.0+

## 2. Group A — Money Movement

| Procedure | Inputs | Owner | Responsibility |
|---|---|---|---|
| `sp_post_entries` | type, from, to, amount, key | A1 | Post a transaction with balanced debit and credit entries |
| `sp_deposit` | account_id, amount, key | A2 | Deposit money into an account |
| `sp_withdraw` | account_id, amount, key | A2 | Withdraw money while checking balance and daily limit |
| `sp_transfer_intra` | from_id, to_id, amount, key | A1 | Transfer money between accounts in the same bank |
| `sp_transfer_inter` | from_id, dest_bank_id, dest_acc_no, amount, key | A2 | Initiate an inter-bank transfer |
| `sp_run_settlement` | None | A1 | Settle pending inter-bank transfers |
| `sp_fail_transfer` | txn_id, reason | A2 | Reverse a failed transfer |

## 3. Group B — Customers, Accounts and Reports

### 3.1 Customer Management — B1

| Procedure | Inputs | Responsibility |
|---|---|---|
| `sp_sign_up` | name, email, phone, password | Register a new customer |
| `sp_log_in` | email, password | Authenticate a customer and return customer ID and role |

### 3.2 Account Management — B2

| Procedure / View | Inputs | Responsibility |
|---|---|---|
| `sp_open_account` | customer_id, bank_id, account_type_id | Open a customer account with a generated account number and check digit |
| `v_account_balance` | None | Display account balances calculated from ledger entries |
| `sp_freeze_account` | account_id | Freeze an account |
| `sp_close_account` | account_id | Close an account only when its balance is zero |

### 3.3 Account History — B1

| Procedure | Inputs | Responsibility |
|---|---|---|
| `sp_account_history` | account_id, from_date, to_date, page | Retrieve paginated account transaction history |
| `sp_balance_at` | account_id, date | Calculate an account balance at a specified past date |

### 3.4 Statements — B2

| Procedure | Inputs | Responsibility |
|---|---|---|
| `sp_generate_statement` | account_id, start, end | Generate an account statement containing opening balance, transaction lines with running balances, and closing balance |

### 3.5 Reconciliation — B2

| Procedure | Inputs | Responsibility |
|---|---|---|
| `sp_run_reconciliation` | None | Check debit-credit equality, compare account balances with ledger-derived balances, and record discrepancies |

## 4. Database Rules

All team members must follow these rules:

1. Every financial transaction must contain at least two ledger entries.
2. Total debit entries must equal total credit entries.
3. Customer account balance is calculated as credits minus debits.
4. Deposits credit the customer account and debit the bank's CASH account.
5. Ledger entries must never be updated or deleted.
6. Financial corrections must be performed using reverse ledger entries.
7. All monetary columns must use `DECIMAL(18,2)`.
8. All transaction amounts must be greater than zero.

## 5. Fixed Database Values

| Column | Allowed Values |
|---|---|
| `CUSTOMER.role` | CUSTOMER, ADMIN |
| `ACCOUNT.account_kind` | CUSTOMER, CASH, CLEARING |
| `ACCOUNT.status` | ACTIVE, FROZEN, CLOSED |
| `TRANSACTIONS.txn_type` | DEPOSIT, WITHDRAWAL, INTRA_TRANSFER, INTER_TRANSFER, SETTLEMENT, REVERSAL |
| `TRANSACTIONS.status` | PENDING, POSTED, SETTLED, FAILED, REVERSED |
| `LEDGER_ENTRY.direction` | D (Debit), C (Credit) |

## 6. Group B2 Implementation Notes

- Account balances displayed by `v_account_balance` must be derived from ledger entries.
- Account closure is permitted only when the account balance is zero.
- Statements must calculate opening and closing balances for the requested period.
- Running balances must be calculated using MySQL window functions (`SUM() OVER`).
- Reconciliation must compare stored account balances with ledger-derived balances.
- Reconciliation discrepancies must be saved in `RECON_DISCREPANCY`.
- Every reconciliation execution must be recorded in `RECON_RUN`.

## 7. Schema Extensions and Pending Decisions

The following items require confirmation before final implementation:

1. **STATEMENT_LINE:** Proposed additional table to persist individual statement transaction lines and their running balances. Requires agreement from both groups because it extends the shared ERD.
2. **Account Number Generation:** Account number format and check-digit algorithm will be finalized with the team.
3. **Procedure Data Types:** Exact SQL parameter types and output conventions will be finalized during implementation.

## 8. Development and Integration Rules

1. Each member works within their assigned folder.
2. No member directly modifies another member's implementation.
3. Changes to shared tables require approval from both groups.
4. All procedures must use the exact agreed names.
5. Each implementation must be tested before merging.
6. All changes must be committed through feature branches and pull requests.
7. SQL files must follow numbered naming conventions.

---

**Project:** LedgerCore  
**Database:** MySQL 8.0+  
**Documentation:** Database Procedure Contract  
**Ownership:** Group A and Group B
