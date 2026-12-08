import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { Archive, ArrowUpRight, Banknote, Calendar, ChevronLeft, ChevronRight, Download, FileText, MoreHorizontal, Plus, Printer, Snowflake, Undo2 } from "lucide-react";
import { api, ApiError, type MyAccount } from "../../lib/api";
import { useMyAccounts, useTypes } from "../../lib/queries";
import { useIdempotencyKey } from "../../lib/idempotency";
import { group4, pkr, sum } from "../../lib/money";
import { TXN_LABEL, bankCode, fullDate, isoDay, time, title } from "../../lib/format";
import { AccountCard } from "../../components/blocks";
import { Banner, Button, Card, CardHead, CloseButton, ConfirmDialog, Dialog, Empty, ErrorState, Field, KV, PageHead, Segmented, Skel, SkeletonRows, StatusDot, btnClass, cx, inputBox, useToast } from "../../components/ui";
import { csvSafe } from "./Activity";

type HistLine = { entry_id: number; posted_at: string; txn_id: number; txn_type: string; direction: "C" | "D"; amount: string; status: string };

export default function Accounts() {
  const { id } = useParams();
  const nav = useNavigate();
  const q = useMyAccounts();
  const [showClosed, setShowClosed] = useState(false);
  const all = q.data ?? [];
  const list = all.filter((a) => showClosed || a.status !== "CLOSED");
  const sel = all.find((a) => a.account_id === Number(id)) ?? list[0];
  const banks = [...new Set(list.map((a) => a.bank_name))];

  if (q.isError) return <><PageHead title="Accounts" /><Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card></>;
  return (
    <>
      <PageHead title="Accounts" sub={q.isLoading ? " " : `${list.length} account${list.length === 1 ? "" : "s"}${banks.length === 1 ? ` at ${banks[0]}` : ""}`}
        right={all.some((a) => a.status === "CLOSED") && <Button kind="ghost" size="sm" onClick={() => setShowClosed(!showClosed)}>{showClosed ? "Hide closed accounts" : "Show closed accounts"}</Button>} />
      <div className="grid grid-cols-[repeat(auto-fill,minmax(250px,1fr))] gap-4 mb-6">
        {q.isLoading ? [0, 1, 2].map((i) => <Skel key={i} className="h-[184px] rounded-xl" />) : (
          <>
            {list.map((a) => <AccountCard key={a.account_id} a={a} selected={sel?.account_id === a.account_id} onClick={() => nav(`/accounts/${a.account_id}`)} />)}
            <Link to="/open" className="rounded-xl border border-dashed border-control-border bg-surface min-h-[184px] flex flex-col items-center justify-center gap-2.5 hover:bg-surface-2 transition-colors">
              <span className="size-10 rounded-full grid place-items-center bg-primary-soft text-primary"><Plus size={20} /></span><b className="text-[15px]">Open account</b>
            </Link>
          </>
        )}
      </div>
      {sel ? <AccountDetail key={sel.account_id} a={sel} /> : !q.isLoading && <Card><Empty title="Open your first account" body="Pick a bank and a type." action={<Link to="/open" className={btnClass()}>Open account</Link>} /></Card>}
    </>
  );
}

function AccountDetail({ a }: { a: MyAccount }) {
  const qc = useQueryClient();
  const toast = useToast();
  const types = useTypes();
  const idem = useIdempotencyKey();
  const [menu, setMenu] = useState(false);
  const [dlg, setDlg] = useState<null | "freeze" | "unfreeze" | "close">(null);
  const [stmt, setStmt] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const today = new Date();
  const [range, setRange] = useState({ start: isoDay(new Date(today.getTime() - 30 * 86400000)), end: isoDay(today) });
  const [page, setPage] = useState(1);
  const [balDay, setBalDay] = useState(isoDay(today));
  const frozen = a.status === "FROZEN", closed = a.status === "CLOSED";
  const limit = types.data?.find((t) => t.type_name === a.type_name)?.daily_limit;

  useEffect(() => {
    if (!menu) return;
    const off = (e: MouseEvent) => { if (!menuRef.current?.contains(e.target as Node)) setMenu(false); };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    document.addEventListener("mousedown", off); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", off); document.removeEventListener("keydown", esc); };
  }, [menu]);

  const hist = useQuery({
    queryKey: ["me", "history", a.account_id, range, page], placeholderData: keepPreviousData,
    queryFn: () => api.get<{ lines: HistLine[]; page: { total_lines: number; total_pages: number } | null }>(`/me/accounts/${a.account_id}/history?start=${range.start}&end=${range.end}&page=${page}`),
  });
  const bal = useMutation({ mutationFn: () => api.get<{ balance: string }>(`/me/accounts/${a.account_id}/balance?on=${balDay}`) });

  const act = useMutation({
    mutationFn: (kind: "freeze" | "unfreeze" | "close") =>
      kind === "freeze" ? api.post(`/me/accounts/${a.account_id}/freeze`)
        : api.post(`/me/accounts/${a.account_id}/${kind === "unfreeze" ? "unfreeze-request" : "closure-request"}`, { key: idem.key }),
    onSuccess: (_r, kind) => {
      idem.reset(); setDlg(null);
      qc.invalidateQueries({ queryKey: ["me"] });
      toast(kind === "freeze" ? { title: "Account frozen", sub: `${bankCode(a.bank_name)} ${title(a.type_name)} •••• ${a.account_number.slice(-4)}` } : { title: "Request sent", sub: "The bank will review it. You'll see it in Requests." });
    },
  });

  const D = {
    freeze: { t: "Freeze this account?", b: "All money in and out stops right away. To use it again, you ask the bank to unfreeze it.", c: "Freeze account", danger: true, icon: <Snowflake size={22} /> },
    unfreeze: { t: "Ask to unfreeze?", b: "The bank reviews your request. You'll see the result in Requests.", c: "Send request", danger: false, icon: <Undo2 size={22} /> },
    close: { t: "Ask to close this account?", b: "Closing is permanent. The bank closes it once the balance is zero and nothing is pending.", c: "Send request", danger: true, icon: <Archive size={22} /> },
  };
  const closeBlocked = dlg === "close" && Number(a.balance) !== 0;
  const lines = hist.data?.lines ?? [];
  const pages = hist.data?.page?.total_pages ?? 1;

  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
      <div className="flex items-center justify-between gap-3 flex-wrap mb-5">
        <div><h2 className="text-lg font-semibold">{bankCode(a.bank_name)} {title(a.type_name)}</h2><p className="mono text-sm text-ink-2 tracking-[.06em]">{group4(a.account_number)}</p></div>
        {!closed && (
          <div className="flex gap-2 relative flex-wrap" ref={menuRef}>
            <Link to={`/send?from=${a.account_id}`} aria-disabled={frozen} className={cx(btnClass("primary"), frozen && "opacity-45 pointer-events-none")} tabIndex={frozen ? -1 : undefined}><ArrowUpRight size={18} />Send</Link>
            <Link to={`/requests?account=${a.account_id}`} aria-disabled={frozen} className={cx(btnClass("secondary"), frozen && "opacity-45 pointer-events-none")} tabIndex={frozen ? -1 : undefined}><Banknote size={18} />Request cash</Link>
            <Button kind="secondary" onClick={() => setStmt(true)}><FileText size={18} />Statement</Button>
            <button type="button" aria-label="More actions" aria-haspopup="menu" aria-expanded={menu} onClick={() => setMenu(!menu)} className="size-11 rounded-md border border-line bg-surface grid place-items-center text-ink-2 hover:bg-surface-2"><MoreHorizontal size={18} /></button>
            <AnimatePresence>
              {menu && (
                <motion.div role="menu" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: 0.18 }}
                  className="absolute right-0 top-12 z-20 w-[260px] bg-surface border border-line rounded-[16px] shadow-raised p-1.5">
                  {!frozen && <MenuItem icon={<Snowflake size={18} />} t="Freeze account" s="Stop all money in and out" onClick={() => { setMenu(false); setDlg("freeze"); }} />}
                  {frozen && <MenuItem icon={<Undo2 size={18} />} t="Ask to unfreeze" s="The bank reviews it" onClick={() => { setMenu(false); setDlg("unfreeze"); }} />}
                  <MenuItem icon={<Archive size={18} />} t="Ask to close" s="Balance must be PKR 0.00" onClick={() => { setMenu(false); setDlg("close"); }} />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}
      </div>
      {frozen && <div className="mb-5"><Banner tone="frozen" icon={<Snowflake size={18} />} action={<Button kind="ghost" size="sm" onClick={() => setDlg("unfreeze")}>Ask to unfreeze</Button>}>This account is frozen. Sending and cash requests are off until the bank unfreezes it.</Banner></div>}

      <div className="grid grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)] gap-6 max-[1100px]:grid-cols-1">
        <Card>
          <CardHead title="History" right={
            <div className="flex items-center gap-2 flex-wrap">
              <label className="sr-only" htmlFor="h-from">From</label>
              <input id="h-from" type="date" value={range.start} max={range.end} onChange={(e) => { setRange({ ...range, start: e.target.value }); setPage(1); }} className="h-9 px-2.5 rounded-sm border border-line bg-surface text-[13px]" />
              <span className="text-ink-3" aria-hidden="true">–</span>
              <label className="sr-only" htmlFor="h-to">To</label>
              <input id="h-to" type="date" value={range.end} min={range.start} onChange={(e) => { setRange({ ...range, end: e.target.value }); setPage(1); }} className="h-9 px-2.5 rounded-sm border border-line bg-surface text-[13px]" />
            </div>} />
          {hist.isLoading ? <SkeletonRows /> : hist.isError ? <ErrorState error={hist.error} retry={() => hist.refetch()} /> : lines.length === 0 ? <Empty icon={<Calendar size={22} />} title="Nothing in this period" body="Pick wider dates." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead><tr className="text-xs text-ink-3 text-left"><th className="font-medium py-2.5 pr-3">Transaction</th><th className="font-medium py-2.5 px-3 text-right">Amount</th><th className="font-medium py-2.5 pl-3 text-right"><span className="sr-only">Status</span></th></tr></thead>
                <tbody>{lines.map((l) => (
                  <tr key={l.entry_id} className="border-t border-line">
                    <td className="py-3.5 pr-3"><div className="font-semibold">{TXN_LABEL[l.txn_type] ?? title(l.txn_type)}</div><div className="text-[13px] text-ink-3">{fullDate(l.posted_at)}, {time(l.posted_at)} · #{l.txn_id}</div></td>
                    <td className={cx("py-3.5 px-3 text-right tnum font-semibold whitespace-nowrap", l.direction === "C" && "text-credit")}>{pkr(l.amount.replace("-", ""), l.direction === "C" ? "in" : "out")}</td>
                    <td className="py-3.5 pl-3 text-right whitespace-nowrap">{l.status === "PENDING" ? <StatusDot status="WAITING" /> : l.status === "REVERSED" || l.status === "FAILED" ? <StatusDot status="FAILED" /> : null}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
          <div className="flex justify-between items-center mt-4 text-[13px] text-ink-3">
            <span>Page {page} of {pages}</span>
            <div className="flex gap-1.5">
              <button type="button" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)} className="size-9 rounded-sm border border-line grid place-items-center disabled:opacity-40"><ChevronLeft size={16} /></button>
              <button type="button" aria-label="Next page" disabled={page >= pages} onClick={() => setPage(page + 1)} className="size-9 rounded-sm border border-line grid place-items-center disabled:opacity-40"><ChevronRight size={16} /></button>
            </div>
          </div>
        </Card>
        <div className="flex flex-col gap-6">
          <Card><CardHead title="Details" />
            <KV k="Bank" v={a.bank_name} /><KV k="Type" v={title(a.type_name)} /><KV k="Balance" v={<span className="tnum">{pkr(a.balance)}</span>} />
            {limit && <KV k="Daily withdrawal limit" v={<span className="tnum">{pkr(limit)}</span>} />}
            <KV k="Opened" v={fullDate(a.opened_at)} />
          </Card>
          <Card><CardHead title="Balance on a date" />
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); bal.mutate(); }}>
              <label className="sr-only" htmlFor="bal-day">Date</label>
              <div className={cx(inputBox(), "flex-1")}><input id="bal-day" type="date" value={balDay} max={isoDay(today)} onChange={(e) => { setBalDay(e.target.value); bal.reset(); }} className="flex-1 bg-transparent outline-none h-[46px]" /></div>
              <Button kind="secondary" type="submit" loading={bal.isPending}>Check</Button>
            </form>
            {bal.isSuccess && <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="mt-3.5 flex justify-between items-baseline" aria-live="polite"><span className="text-[13px] text-ink-3">End of {fullDate(balDay)}</span><b className="tnum text-[22px] tracking-[-0.02em]">{pkr(bal.data.balance)}</b></motion.div>}
            {bal.isError && <p className="text-xs text-debit mt-2" role="alert">{(bal.error as ApiError).message}</p>}
          </Card>
        </div>
      </div>

      {dlg && (
        <ConfirmDialog open onClose={() => { setDlg(null); act.reset(); }} title={D[dlg].t} body={D[dlg].b} confirm={D[dlg].c} danger={D[dlg].danger} icon={D[dlg].icon}
          loading={act.isPending} disabled={closeBlocked} onConfirm={() => act.mutate(dlg)}>
          {closeBlocked && <div className="mt-4 px-3.5 py-3 rounded-[14px] bg-debit-soft text-debit text-sm">Balance is {pkr(a.balance)}. Move the money out first.</div>}
          {act.isError && <p role="alert" className="mt-3 text-sm text-debit">{(act.error as ApiError).message}</p>}
        </ConfirmDialog>
      )}
      <StatementDrawer open={stmt} onClose={() => setStmt(false)} a={a} />
    </motion.div>
  );
}

function MenuItem({ icon, t, s, onClick }: { icon: React.ReactNode; t: string; s: string; onClick: () => void }) {
  return (
    <button type="button" role="menuitem" onClick={onClick} className="flex gap-3 items-center w-full px-3 py-2.5 rounded-[10px] text-left text-sm font-medium hover:bg-surface-2">
      <span className="text-ink-2">{icon}</span><span>{t}<small className="block text-xs text-ink-3 font-normal">{s}</small></span>
    </button>
  );
}

type Stmt = { head: { statement_id: number; period_start: string; period_end: string; opening_balance: string; closing_balance: string }; lines: { entry_id: number; direction: "C" | "D"; amount: string; running_balance: string; posted_at: string }[] };
function StatementDrawer({ open, onClose, a }: { open: boolean; onClose: () => void; a: MyAccount }) {
  const t = new Date();
  const periods = {
    this: { start: isoDay(new Date(t.getFullYear(), t.getMonth(), 1)), end: isoDay(t) },
    last: { start: isoDay(new Date(t.getFullYear(), t.getMonth() - 1, 1)), end: isoDay(new Date(t.getFullYear(), t.getMonth(), 0)) },
  };
  const [p, setP] = useState<"this" | "last" | "custom">("this");
  const [custom, setCustom] = useState(periods.this);
  const range = p === "custom" ? custom : periods[p];
  const bad = range.end < range.start;
  const gen = useMutation({ mutationFn: () => api.post<Stmt>(`/me/accounts/${a.account_id}/statement`, range) });
  useEffect(() => { gen.reset(); }, [p, custom.start, custom.end, open]); // eslint-disable-line react-hooks/exhaustive-deps
  const s = gen.data;
  const inn = sum(s ? s.lines.filter((l) => l.direction === "C").map((l) => l.amount) : []);
  const out = sum(s ? s.lines.filter((l) => l.direction === "D").map((l) => l.amount) : []);
  const csv = () => {
    if (!s) return;
    const rows = [["posted_at", "direction", "amount", "running_balance"], ...s.lines.map((l) => [l.posted_at, l.direction === "C" ? "in" : "out", l.amount, l.running_balance])];
    const blob = new Blob([rows.map((r) => r.map((v) => `"${csvSafe(String(v))}"`).join(",")).join("\n")], { type: "text/csv" });
    const el = document.createElement("a"); el.href = URL.createObjectURL(blob); el.download = `statement-${a.account_number.slice(-4)}-${range.start}.csv`; el.click();
  };
  return (
    <Dialog open={open} onClose={onClose} label="Statement" side>
      <div className="flex flex-col gap-5">
        <div className="flex justify-between items-center"><h2 className="text-lg font-semibold">Statement</h2><CloseButton onClick={onClose} /></div>
        <Segmented label="Period" value={p} onChange={setP} options={[{ value: "this", label: "This month" }, { value: "last", label: "Last month" }, { value: "custom", label: "Custom" }]} />
        {p === "custom" && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="From" htmlFor="st-from"><input id="st-from" type="date" value={custom.start} onChange={(e) => setCustom({ ...custom, start: e.target.value })} className={cx(inputBox(bad), "w-full")} /></Field>
            <Field label="To" htmlFor="st-to" error={bad ? "The end date is before the start date." : null}><input id="st-to" type="date" value={custom.end} onChange={(e) => setCustom({ ...custom, end: e.target.value })} className={cx(inputBox(bad), "w-full")} /></Field>
          </div>
        )}
        {!s && <Button onClick={() => gen.mutate()} loading={gen.isPending} disabled={bad}>Create statement</Button>}
        {gen.isError && <p role="alert" className="text-sm text-debit">{(gen.error as ApiError).message}</p>}
        {s && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-col gap-4">
            <div className="rounded-lg bg-surface-2 p-5">
              <div className="text-[13px] text-ink-3">{bankCode(a.bank_name)} {title(a.type_name)} · {fullDate(s.head.period_start)} – {fullDate(s.head.period_end)}</div>
              <div className="mt-2"><KV k="Opening" v={<span className="tnum">{pkr(s.head.opening_balance)}</span>} /><KV k="Money in" v={<span className="tnum text-credit">{pkr(inn, "in")}</span>} /><KV k="Money out" v={<span className="tnum">{pkr(out, "out")}</span>} /><KV k="Closing" v={<span className="tnum font-bold">{pkr(s.head.closing_balance)}</span>} /></div>
            </div>
            <span className="text-[13px] text-ink-3">{s.lines.length} line{s.lines.length === 1 ? "" : "s"} · statement #{s.head.statement_id}</span>
            <div className="flex gap-2.5"><Button kind="secondary" className="flex-1" onClick={() => window.print()}><Printer size={18} />Print</Button><Button className="flex-1" onClick={csv}><Download size={18} />Download CSV</Button></div>
          </motion.div>
        )}
      </div>
    </Dialog>
  );
}
