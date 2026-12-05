# LedgerCore

A small core-banking database in **MySQL 8**. Customers open accounts at banks, deposit, withdraw and send money (same bank or another bank). Every movement is saved as a **double-entry ledger** (each transaction has debit and credit lines that add up to the same amount), so every balance can be checked and reconciled.

Database Systems course project · 4 members · 2 groups

| Group | Works on | Person 1 | Person 2 |
|---|---|---|---|
| **A** | Money movement: deposit, withdraw, transfers, settlement | A1: Amna Mirza | A2: Bismah Adil |
| **B** | Customers, accounts, reports and security | B1: ________ | B2: ________ |

---

## What you need

| Tool | Why |
|---|---|
| **MySQL 8.0.16 or newer** | The database. 8.0.16+ is needed so `CHECK` constraints work. |
| **MySQL Workbench** | Write and run SQL, see the tables |
| **Git** (+ GitHub Desktop if you prefer buttons) | Get the code and share changes |
| **VS Code** (optional) | Edit SQL files (extensions: "MySQL", "GitLens") |

Check your MySQL version in Workbench: `SELECT VERSION();`

---

## Folders

```
ledgercore/
├── db/
│   ├── 00_shared/     tables + starting data (both groups agree)
│   ├── 10_group_a/    A1 and A2 work here   (files 101_, 102_, ...)
│   └── 20_group_b/    B1 and B2 work here   (files 201_, 202_, ...)
├── sample_data/       test data for each group
├── tests/             test scripts
├── docs/              ERD, contract.md, report, GitHub setup
└── README.md
```

Files are numbered so they run in the right order.

---

## How to run the project

The database is called **`ledgercore`**. The first file in `db/00_shared/` creates it.

### Option 1: MySQL Workbench (easiest)

1. Get the latest code: `git checkout main` then `git pull`.
2. Open Workbench and connect to your local MySQL.
3. Run the files **in this order**. For each one: *File → Open SQL Script*, then click the **lightning icon** (run all):
   1. every file in `db/00_shared/` (in number order)
   2. every file in `db/10_group_a/` (in number order)
   3. every file in `db/20_group_b/` (in number order)
   4. every file in `sample_data/`
4. Run the tests in `tests/`. Each test shows a table of checks with **PASS / FAIL** and a count at the end.
   - `tests/a1_unit_tests.sql`: Group A core (post entries, same-bank transfer, settlement)
   - `tests/full_flow_test.sql`: the whole system, start to end

You can run everything again at any time. Every file drops and re-creates its own objects.

### Option 2: command line (Git Bash on Windows, or Terminal on Mac/Linux)

From the `ledgercore` folder:

```bash
read -s -p "MySQL root password: " MYSQL_PWD; export MYSQL_PWD; echo
for f in db/00_shared/*.sql db/10_group_a/*.sql db/20_group_b/*.sql sample_data/*.sql; do
  echo "Running $f"
  mysql -u root < "$f" || { echo "FAILED: $f"; break; }
done
mysql -u root ledgercore < tests/full_flow_test.sql
```

If `mysql` is "not found", add MySQL's `bin` folder to your PATH (on Windows usually `C:\Program Files\MySQL\MySQL Server 8.0\bin`).

### Scheduled payments

The daily payment job is a MySQL **EVENT**. Events only run when the scheduler is on:

```sql
SET GLOBAL event_scheduler = ON;
```

---

## Rules for SQL files

- Start every file with `USE ledgercore;` (except the first shared file, which creates the database).
- Make every file safe to run again: `DROP PROCEDURE IF EXISTS ...` before `CREATE PROCEDURE ...`.
- Use `DELIMITER $$ ... $$ DELIMITER ;` around procedures, functions, triggers and events.
- Use the exact procedure names and fixed values from the project plan (Section 3 and Section 8).
- Money is always `DECIMAL(18,2)` and always more than 0.
- Ledger lines are never updated or deleted. To undo something, post reverse lines.

### Group A file numbers

| File | Owner | What |
|---|---|---|
| `101_sp_post_entries.sql` | A1 | `fn_bank_account`, `sp_post_entries` (core) |
| `102_sp_deposit_withdraw.sql` | A2 | `sp_deposit`, `sp_withdraw` |
| `103_sp_transfer_intra.sql` | A1 | `sp_transfer_intra` |
| `104_sp_transfer_inter.sql` | A2 | `sp_transfer_inter` |
| `105_sp_run_settlement.sql` | A1 | `sp_run_settlement` |
| `106_sp_fail_transfer.sql` | A2 | `sp_fail_transfer` |
| `107_ev_scheduled_payments.sql` | A2 | daily EVENT for scheduled payments |

How to call `sp_post_entries` from your own procedures: see `db/10_group_a/README.md`.

---

## Working with Git (every task)

1. `git checkout main` then `git pull`
2. `git checkout -b a1/uc8-transfer` (your id + use case)
3. Write and test your SQL in Workbench
4. `git add .` then `git commit -m "UC8: same-bank transfer"`
5. `git push -u origin a1/uc8-transfer`
6. On GitHub, open a **Pull Request** into `main`
7. Your group partner reviews and clicks **Approve** (A1 ↔ A2, B1 ↔ B2). Changes in `db/00_shared/` need one approval from **each** group.
8. **Merge**, then move the card to **Done** on the board

Never push straight to `main`. Merge to `main` at least once a week.

---

## Common problems

| Problem | Fix |
|---|---|
| `Error 1175: You are using safe update mode` | Workbench blocks `UPDATE`/`DELETE` that don't use the primary key in `WHERE`. Use the primary key, or turn it off: *Edit → Preferences → SQL Editor → untick "Safe Updates"*, then reconnect. |
| `Error 1418: ... binary logging is enabled` when creating a function | Add `READS SQL DATA` (or `DETERMINISTIC`) to the function. |
| `CHECK` constraint is ignored | Your MySQL is older than 8.0.16. Update it. |
| Scheduled payments never run | `SET GLOBAL event_scheduler = ON;` |
| `Unknown database 'ledgercore'` | Run the `db/00_shared/` files first. |
