# GitHub collaboration workflow

This repository already exists; this guide covers routine collaboration, not initial project or task-board setup.

## Contributing changes

1. Update your local `main` branch before starting work.
2. Create a focused branch, for example `b2/statement-fix`.
3. Keep changes within the assigned area. Coordinate changes to shared schema, stored procedure contracts, or cross-group interfaces before editing.
4. Run the relevant SQL tests or application checks on a disposable local environment. Never include real credentials, local `secrets.toml`, or database exports.
5. Commit the focused change and push the branch.
6. Open a pull request targeting `main`; describe the behavior changed, tests run, and any manual setup required.
7. Request review from the partner/group responsible for the affected area. Changes to `db/00_shared/` require review from both groups.
8. Merge only after required reviews and checks are complete.

Never commit directly to `main` when branch protection is enabled. Do not run `001_core_tables.sql`, `040_a2_transactions_ledger.sql`, or `299_security_roles.sql` against a shared server as part of routine review: the first drops the `ledgercore` schema, the second drops/recreates transaction and ledger tables, and the last drops/recreates named server-level MySQL users and roles.

## Repository security

- Keep personal database passwords in the ignored `app/.streamlit/secrets.toml`; commit only `app/secrets.toml.example`.
- Do not commit `.env` files, exports, test output containing sensitive information, or production data.
- The project contains coursework demo credentials. Treat them as public and never reuse them outside the local demo.
