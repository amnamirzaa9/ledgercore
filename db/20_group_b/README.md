# Group B: customers, accounts, history, and reports

These scripts depend on the shared base tables and, where noted, the transaction ledger. Start with the setup order in the repository [README](../../README.md).

## Files

| File | Contents |
|---|---|
| `201_sp_sign_up_log_in.sql` | Customer authentication, connection-bound sessions, and account-visibility helpers |
| `202_sp_history_balance_at.sql` | Account history and balance-at-date routines; requires the ledger and `201` |
| `203_create_reporting_tables.sql` | Statement and reconciliation tables |
| `204_v_account_balance.sql` | Cached versus ledger-derived balance view |
| `205_sp_freeze_account.sql` | Customer account freeze |
| `206_sp_close_account.sql` | Zero-ledger-balance account closure |
| `207_sp_open_account.sql` | Customer account creation and Luhn account-number generation |
| `208_sp_generate_statement.sql` | Persistent statement header and line generation |
| `209_sp_run_reconciliation.sql` | Persistent reconciliation runs and discrepancies |
| `210_workflow_requests.sql` | Request workflow table, procedures, and customer request view |
| `211_qa_hardening.sql` | Date-range indexes and the hourly `ev_cleanup_sessions` event (QA pass); safe to rerun |
| `299_security_roles.sql` | App views, MySQL roles, app logins, and grants; run last if authorized |

Run `210_workflow_requests.sql` after the base procedures and before `299_security_roles.sql`; the app's admin and customer request pages require its objects. `299_security_roles.sql` preserves existing users, roles, and passwords, but resets and reapplies role privileges. Use an appropriately privileged database account and obtain authorization before running it on a shared server. It also creates `v_my_accounts` and `v_my_ledger`, which the Streamlit app expects.

The optional `sample_data/` loader is not starting data and is not part of this group's setup or test files. Run it only as described in the root README; it uses the account and money-movement procedures rather than setting cached balances directly.
