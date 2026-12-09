# LedgerCore web app

React 18 + TypeScript + Tailwind CSS 4 front end that implements the LedgerCore design system
([`docs/design/LedgerCore_Design_Handoff.md`](../docs/design/LedgerCore_Design_Handoff.md)).
It talks only to the API in [`../api`](../api); every money action ends in a stored procedure.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api to http://localhost:8000
npm run build      # type-checks, then writes dist/ (served by the API at http://localhost:8000)
```

Start the API first (see the root README). Node 20+.
For Vercel, set `LEDGERCORE_API_ORIGIN` to the backend's HTTPS origin; the
programmatic config proxies `/api` and enables direct refreshes on React
routes. The browser uses relative API paths, so do not set `VITE_API_URL`.
See the root [`deploy.md`](../deploy.md) for deployment details.

## Structure

```text
src/tokens.css        design tokens from the UI kit (light + high-contrast dark), unchanged
src/index.css         Tailwind @theme mapped to the tokens, base layer, small component classes
src/lib/              api client, money (decimal strings, exact paisa sums), motion presets,
                      theme (circular reveal), idempotency keys, formatting, react-query hooks
src/components/ui.tsx Button, Card, Field/inputs, AmountField, Segmented, Dialog (side drawer,
                      bottom sheet on phones), ConfirmDialog, toasts, skeletons, empty/error states
src/components/blocks.tsx  account card, count-up money, transaction row, success halo, charts
src/components/shell.tsx   app shell: sidebar (desktop), icon rail (tablet), bottom tabs (phone)
src/routes/           AuthPage, customer/*, admin/*
e2e/e2e_web.py        Playwright end-to-end test (43 checks) — see the root README
```

## Rules this code keeps

- Amounts are strings from input to database. `lib/money.ts` formats and adds them in whole paisa
  (BigInt); nothing money-related goes through floating point. Inputs accept at most two decimals.
- Every write sends an idempotency key that is renewed only after success, and buttons ignore the
  second click of a double-click, so one action posts once.
- The browser never sees database credentials or a session token: the API keeps the session and
  sets an HttpOnly, SameSite=Strict cookie. Writes carry the `X-LedgerCore: 1` header.
- Role checks in the UI are for navigation only. The API and the MySQL grants enforce them.
- Motion respects `prefers-reduced-motion` (`MotionConfig reducedMotion="user"`).
