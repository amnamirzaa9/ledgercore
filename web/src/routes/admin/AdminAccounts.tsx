import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Archive, ChevronLeft, ChevronRight, Info, Search, Snowflake } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { group4, pkr } from "../../lib/money";
import { TXN_LABEL, title, when } from "../../lib/format";
import { Banner, BankChip, Button, Card, CardHead, ConfirmDialog, Empty, ErrorState, KV, Mark, PageHead, Segmented, SkeletonRows, StatusDot, cx, useToast } from "../../components/ui";
import { SearchBox, Table, rowBtn, rowKeys, td } from "./common";

type A = { account_id: number; account_number: string; customer_id: number | null; owner: string; bank_code: string; bank_name: string; account_kind: string; type_name: string; daily_limit: string; balance: string; status: string; opened_at: string };
type D = A & { email: string | null; ledger_balance: string; pending_txns: number; pending_requests: number; withdrawn_today: string };
type L = { entry_id: number; posted_at: string; txn_id: number; txn_type: string; status: string; direction: "C" | "D"; amount: string };

export default function AdminAccounts() {
  const { id } = useParams();
  return id ? <Detail id={Number(id)} /> : <List />;
}

function List() {
  const nav = useNavigate();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<"All" | "ACTIVE" | "FROZEN" | "CLOSED">("All");
  const [kind, setKind] = useState<"CUSTOMER" | "All">("CUSTOMER");
  useEffect(() => { const t = setTimeout(() => setQ(text), 300); return () => clearTimeout(t); }, [text]);
  const list = useQuery({ queryKey: ["admin", "accounts", q, status, kind], placeholderData: keepPreviousData, queryFn: () => api.get<A[]>(`/admin/accounts?q=${encodeURIComponent(q)}&status=${status}&kind=${kind}`) });
  return (
    <>
      <PageHead title="Accounts" sub="Every account. Open one to freeze or close it." />
      <Card className="mb-6 p-4"><div className="flex gap-3 flex-wrap items-center">
        <div className="flex-[2_1_280px]"><SearchBox label="Search accounts" value={text} onChange={setText} placeholder="Owner, email or account number" /></div>
        <Segmented label="Status" value={status} onChange={setStatus} options={[{ value: "All", label: "All" }, { value: "ACTIVE", label: "Active" }, { value: "FROZEN", label: "Frozen" }, { value: "CLOSED", label: "Closed" }]} />
        <Segmented label="Kind" value={kind} onChange={setKind} options={[{ value: "CUSTOMER", label: "Customer" }, { value: "All", label: "Incl. bank" }]} />
      </div></Card>
      <Card>
        {list.isLoading ? <SkeletonRows /> : list.isError ? <ErrorState error={list.error} retry={() => list.refetch()} /> : !list.data!.length ? <Empty icon={<Search size={22} />} title="No accounts match" body="Change the filters." /> : (
          <Table head={["Account", "Owner", "Bank", "Type", " Balance", "", ""]}>
            {list.data!.map((a) => (
              <tr key={a.account_id} className={rowBtn} {...rowKeys(() => nav(`/admin/accounts/${a.account_id}`))}>
                <td className={cx(td, "mono text-[13px]")}>{group4(a.account_number)}</td><td className={cx(td, "font-medium max-w-[240px] truncate")}>{a.owner}</td><td className={td}><BankChip code={a.bank_code} /></td>
                <td className={td}>{title(a.type_name)}</td><td className={cx(td, "text-right tnum")}>{pkr(a.balance)}</td><td className={td}><StatusDot status={a.status} /></td><td className={td}><ChevronRight size={16} className="text-ink-3" /></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}

function Detail({ id }: { id: number }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["admin", "account", id], queryFn: () => api.get<{ account: D; ledger: L[] }>(`/admin/accounts/${id}`) });
  const [dlg, setDlg] = useState<"freeze" | "close" | null>(null);
  const act = useMutation({
    mutationFn: (k: "freeze" | "close") => api.post(`/admin/accounts/${id}/${k}`),
    onSuccess: (_r, k) => { setDlg(null); qc.invalidateQueries({ queryKey: ["admin"] }); toast({ title: k === "freeze" ? "Account frozen" : "Account closed", sub: q.data ? `•••• ${q.data.account.account_number.slice(-4)}` : undefined }); },
  });
  if (q.isLoading) return <Card className="mt-6"><SkeletonRows /></Card>;
  if (q.isError) return <Card className="mt-6"><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  const { account: a, ledger } = q.data!;
  const mismatch = Number(a.balance) !== Number(a.ledger_balance);
  const canClose = Number(a.ledger_balance) === 0 && !a.pending_txns && !a.pending_requests;
  return (
    <>
      <Link to="/admin/accounts" className="inline-flex items-center gap-1.5 text-sm font-medium text-primary mt-2 mb-4"><ChevronLeft size={16} />Accounts</Link>
      <div className="grid grid-cols-[360px_minmax(0,1fr)] gap-6 mb-6 items-start max-[1000px]:grid-cols-1">
        <div className={cx("ink-surface rounded-xl p-[22px] min-h-[200px] flex flex-col justify-between shadow-raised", a.status === "CLOSED" && "opacity-60")}>
          <div className="flex justify-between"><div><div className="font-semibold">{a.bank_name}</div><div className="text-[13px] text-hero-muted">{title(a.type_name)} · {a.account_kind.toLowerCase()}</div></div><Mark size={26} variant="light" /></div>
          <div><div className="tnum text-[26px]/8 font-semibold tracking-[-0.02em]">{pkr(a.balance)}</div><div className="mono text-[13px] text-hero-muted">{group4(a.account_number)}</div></div>
        </div>
        <div className="flex flex-col gap-4">
          {mismatch && <Banner tone="debit" icon={<AlertTriangle size={18} />}><b className="font-semibold">Saved balance doesn't match the ledger.</b> Ledger says {pkr(a.ledger_balance)}. Run reconciliation and stop manual changes.</Banner>}
          {a.status === "FROZEN" && <Banner tone="frozen" icon={<Snowflake size={18} />}>Frozen. It's unfrozen by approving the customer's unfreeze request in Approvals.</Banner>}
          <Card>
            <CardHead title={a.owner} sub={a.email ?? undefined} right={a.customer_id ? <Link to={`/admin/customers/${a.customer_id}`} className="text-sm font-semibold text-primary inline-flex items-center gap-1">Customer profile<ChevronRight size={14} /></Link> : undefined} />
            {a.account_kind === "CUSTOMER" && a.status !== "CLOSED" && (
              <div className="flex gap-2 flex-wrap">
                <Button kind="secondary" disabled={a.status !== "ACTIVE"} onClick={() => setDlg("freeze")}><Snowflake size={18} />Freeze</Button>
                <Button kind="secondary" onClick={() => setDlg("close")}><Archive size={18} />Close</Button>
              </div>
            )}
          </Card>
        </div>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.7fr)] gap-6 max-[1100px]:grid-cols-1">
        <Card><CardHead title="Details" />
          <KV k="Status" v={a.status === "ACTIVE" ? "Active" : <StatusDot status={a.status} />} /><KV k="Daily withdrawal limit" v={<span className="tnum">{pkr(a.daily_limit)}</span>} />
          <KV k="Withdrawn today" v={<span className="tnum">{pkr(a.withdrawn_today)}</span>} /><KV k="Saved balance" v={<span className="tnum">{pkr(a.balance)}</span>} />
          <KV k="Ledger balance" v={<span className={cx("tnum", mismatch && "text-debit")}>{pkr(a.ledger_balance)}</span>} /><KV k="Pending" v={`${a.pending_txns} transfer(s), ${a.pending_requests} request(s)`} />
        </Card>
        <Card><CardHead title="Ledger entries" sub="Latest 25 lines" />
          {!ledger.length ? <p className="text-sm text-ink-3">No entries.</p> : (
            <Table head={["Entry", "Posted", "Type", "", " Amount"]}>
              {ledger.map((l) => (
                <tr key={l.entry_id}><td className={cx(td, "mono text-xs text-ink-3")}>{l.entry_id}</td><td className={cx(td, "text-ink-2")}>{when(l.posted_at)}</td><td className={td}>{TXN_LABEL[l.txn_type]}</td>
                  <td className={td}><StatusDot status={l.status === "FAILED" ? "REVERSED" : l.status} /></td><td className={cx(td, "text-right tnum font-semibold", l.direction === "C" && "text-credit")}>{pkr(l.amount, l.direction === "C" ? "in" : "out")}</td></tr>
              ))}
            </Table>
          )}
        </Card>
      </div>
      <ConfirmDialog open={dlg === "freeze"} onClose={() => { setDlg(null); act.reset(); }} title="Freeze account?" danger confirm="Freeze account" icon={<Snowflake size={22} />} loading={act.isPending} onConfirm={() => act.mutate("freeze")}
        body="All payments in and out are blocked. There is no direct unfreeze: the customer asks, and you approve it in Approvals.">
        {act.isError && <p role="alert" className="mt-3 text-sm text-debit">{(act.error as ApiError).message}</p>}
      </ConfirmDialog>
      <ConfirmDialog open={dlg === "close"} onClose={() => { setDlg(null); act.reset(); }} title="Close account?" danger confirm="Close account" icon={<Archive size={22} />} loading={act.isPending} disabled={!canClose} onConfirm={() => act.mutate("close")}
        body="Closing is permanent. It is allowed only when the ledger balance is zero and nothing is pending.">
        <div className="mt-3"><KV k="Ledger balance" v={<span className="tnum">{pkr(a.ledger_balance)}</span>} /><KV k="Pending transfers" v={a.pending_txns} /><KV k="Pending requests" v={a.pending_requests} /></div>
        {!canClose && <div className="mt-3 flex gap-2 px-3.5 py-3 rounded-[14px] bg-debit-soft text-debit text-sm"><Info size={16} className="shrink-0 mt-0.5" />Can't close yet: the balance must be zero and nothing pending.</div>}
        {act.isError && <p role="alert" className="mt-3 text-sm text-debit">{(act.error as ApiError).message}</p>}
      </ConfirmDialog>
    </>
  );
}
