# GitHub setup (A1, Phase 0)

These steps need A1's own GitHub account, so A1 does them by hand. Takes about 20 minutes.

## Before you start: public or private?

Protecting `main` (step 4) is free on **public** repos. On a **private** repo it needs GitHub Pro.

- If your teacher wants the repo private, get **GitHub Pro free** with the GitHub Student Developer Pack: https://education.github.com/pack (sign up with your university email). Make the repo under **your personal account**, not an organization.
- If public is fine, you don't need anything extra.

## 1. Make the repo

1. On GitHub: **+** (top right) → **New repository**
2. Name: `ledgercore`. Choose Public or Private (see above).
3. **Don't** tick "Add a README" (we already have one). Click **Create repository**.

## 2. Upload the starting folders

Unzip `ledgercore.zip`, open Git Bash inside the `ledgercore` folder, and run (replace `YOUR-USERNAME`):

```bash
git init
git add .
git commit -m "Phase 0: folders, README, Group A core"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/ledgercore.git
git push -u origin main
```

(Or in GitHub Desktop: *File → Add local repository* → choose the folder → *Publish repository*.)

## 3. Add the other 3 members

**Settings → Collaborators** (on an organization repo it is *Collaborators and teams*) → **Add people** → type each member's GitHub username → choose **Write** if asked. Each member must **accept the email invite**.

## 4. Protect `main`

**Settings → Branches → Add branch protection rule** (newer screens: **Settings → Rules → Rulesets → New branch ruleset**, target = default branch):

- Branch name pattern: `main`
- ✅ **Require a pull request before merging**
  - ✅ Require approvals: **1**
- ✅ **Do not allow bypassing the above settings** (so the rule applies to you too)
- Force pushes and deletion stay blocked (that's the default)

Click **Create** / **Save**. Test it: a direct `git push` to `main` should now be refused.

The rule "changes in `db/00_shared/` need one approval from each group" can't be enforced by GitHub on a free plan. It is a team rule: the reviewer checks it.

## 5. Make the task board

1. In the repo: **Projects** tab → **New project** → choose the **Board** template → name it `LedgerCore`.
2. Rename the columns to **To do → Doing → Done** (click the column's **⋯** menu → Rename).
3. Add the cards below. In each column click **+ Add item** and type the title. Click a card to assign the person.

### Cards

**Phase 0: Setup**
- A1 · Repo, folders, protect main, board, README
- A2 · CREATE TABLE: TRANSACTIONS, LEDGER_ENTRY, INTERBANK_TRANSFER, SCHEDULED_PAYMENT
- A2 · Trigger blocking UPDATE/DELETE on LEDGER_ENTRY
- A2 · Sample customers and accounts for Group A
- B1 · CREATE TABLE: BANK, ACCOUNT_TYPE, CUSTOMER, ACCOUNT
- B1 · Starting data: 3 banks, account types, CASH + CLEARING per bank
- B2 · CREATE TABLE: STATEMENT, RECON_RUN, RECON_DISCREPANCY
- B2 · Sample ledger entries for Group B
- B2 · docs/contract.md (procedure list)

**Phase 1: Basics**
- A1 · sp_post_entries (Core)
- A2 · sp_deposit, sp_withdraw (UC6, UC7)
- B1 · sp_sign_up, sp_log_in (UC1, UC2)
- B2 · sp_open_account, v_account_balance, sp_freeze_account, sp_close_account (UC3–UC5)

**Phase 2: Transfers**
- A1 · sp_transfer_intra (UC8, UC12)
- A2 · sp_transfer_inter (UC9)
- B1 · sp_account_history, sp_balance_at (UC14, UC16)
- B2 · sp_generate_statement (UC15)

**Phase 3: Settle and secure**
- A1 · sp_run_settlement (UC10)
- A2 · sp_fail_transfer + scheduled payment EVENT (UC11, UC13)
- B1 · MySQL roles: customer and admin (UC18)
- B2 · sp_run_reconciliation (UC17)

**Phase 4: Finish**
- A1 · Full test: sign up → … → reconcile
- A2 · Test Group B's procedures, report bugs as Issues
- B1 · Test Group A's procedures, report bugs (+ optional Streamlit demo)
- B2 · Final report, final ERD, slides
