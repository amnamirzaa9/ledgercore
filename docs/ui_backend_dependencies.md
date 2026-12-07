# UI ↔ backend dependencies (Figma implementation)

The Streamlit UI uses only the stored procedures, views and tables that exist in this repository. This document lists where the Figma designs go beyond what the backend supports today, and backend issues found while testing. Fixing these belongs to the database/workflow work, not the UI.

## Backend issues found during testing

1. **Fixed: `299_security_roles.sql` now tolerates missing grants.** Its `REVOKE` statements target privileges that do not exist yet on a brand-new MySQL server. The script now handles errors 1141, 1147 and 1403 around the schema, per-object and procedure revokes, so existing grants are removed while absent grants do not stop setup. The per-loop handlers are scoped to the revoke statements so cursor end-of-data handling remains unchanged.
2. **The previous UI's "My submitted requests" list failed for customers** with error 1370. It called `fn_current_customer()` from the app, and the customer role has no `EXECUTE` on functions. The new UI reads `v_my_account_requests` without that filter; the view already filters by the logged-in customer. This was an app bug, now fixed in the app. No backend change is needed.

## Designed features that need backend support

| Figma feature | Status in the UI | Missing backend piece |
|---|---|---|
| Audit / activity log | Shows activity derived from existing records, with a banner saying so | An append-only `AUDIT_LOG` (or login-history) table written by procedures. Logins, failed sign-ins and admin views are not recorded today. |
| Admin unfreeze button | Explained in the UI: unfreezing happens by approving the customer's unfreeze request | An admin `sp_unfreeze_account` if a direct unfreeze is wanted |
| Editing customer profiles (admin) | Customers page is read-only | Procedures to update name, phone or email |
| Settings: edit banks, account types, daily limits | Read-only reference data | Procedures to manage `BANK` / `ACCOUNT_TYPE` |
| Statement history (list of past statements) for customers | Customers can generate statements and download or print them | A `v_my_statements` view (customers cannot read `STATEMENT`). Every generation already persists a statement. |
| Full transaction history beyond 200 lines on the customer Transactions page | The page shows the latest 200 lines (the cap in `sp_my_activity`); per-account date-range history is on Account details | A paged activity procedure |
| Creating or editing scheduled payments | The admin list and "Pay due now" work | Procedures to create, pause or edit `SCHEDULED_PAYMENT` |
| Password reset / change password | Not shown | Procedures for password change and reset |
| Recipient name before an inter-bank transfer | Shown as a masked name from `sp_find_account` | Nothing missing |
| Settlement scoped to selected transfers | Not offered; the UI warns that settlement is global | A scoped settlement procedure, if wanted |

No screen simulates success for a missing feature, writes to tables directly, or calls a procedure that does not exist.
