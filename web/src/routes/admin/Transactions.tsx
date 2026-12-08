import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CheckCircle2, AlertTriangle, Download, Search } from "lucide-react";
import { api } from "../../lib/api";
import { pkr, sum } from "../../lib/money";
import { TXN_LABEL, fullDate, time, when } from "../../lib/format";
import { BankChip, Card, CloseButton, Dialog, Empty, ErrorState, KV, PageHead, SkeletonRows, StatusDot, Button, cx, inputBox } from "../../components/ui";
import { csvSafe } from "../customer/Activity";
import { Pager, SearchBox, Table, party, rowBtn, rowKeys, td, type Txn } from "./common";

type Page = { rows: Txn[]; total: number; page: number; pages: number };
type Line = { entry_id: number; posted_at: string; direction: "C" | "D"; amount: string; account_number: string; account_kind: string; bank_code: string; owner: string | null };

export default function Transactions() {
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [type, setType] = useState("All");
  const [status, setStatus] = useState("All");
  const [days, setDays] = useState("30");
  const [page, setPage] = useState(1);
  const openId = Number(params.get("open")) || null;
  useEffect(() => { const t = setTimeout(() => { setQ(text); setPage(1); }, 300); return () => clearTimeout(t); }, [text]);

  const list = useQuery({
    queryKey: ["admin", "txns", q, type, status, days, page], placeholderData: keepPreviousData,
    queryFn: () => api.get<Page>(`/admin/transactions?q=${encodeURIComponent(q)}&type=${type}&status=${status}&days=${days}&page=${page}`),
  });
  const rows = list.data?.rows ?? [];
  const exportPage = () => {
    const head = ["ref", "time", "type", "from", "to", "amount", "status"];
    const body = rows.map((t) => [t.txn_id, t.created_at, TXN_LABEL[t.txn_type], party(t.from_owner, t.from_kind, t.from_bank, t.from_account), party(t.to_owner, t.to_kind, t.to_bank, t.to_account), t.amount, t.status]
      .map((v) => `"${csvSafe(String(v)).replace(/"/g, '""')}"`).join(","));
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([[head.join(","), ...body].join("\n")], { type: "text/csv" })); a.download = `transactions-p${page}.csv`; a.click();
  };
  const sel = (label: string, value: string, set: (v: string) => void, opts: [string, string][]) => (
    <label className="flex flex-col gap-2 text-[13px] font-medium text-ink-2">{label}
      <select value={value} onChange={(e) => { set(e.target.value); setPage(1); }} className={cx(inputBox(), "min-h-11 text-[15px] text-ink font-normal")}>{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
    </label>
  );

  return (
    <>
      <PageHead title="Transactions" sub="Search every transaction. Open one to see its ledger lines." right={<Button kind="secondary" onClick={exportPage} disabled={!rows.length}><Download size={18} />Export page</Button>} />
      <Card className="mb-6">
        <div className="grid grid-cols-[2fr_1fr_1fr_1fr] gap-3 items-end max-[1000px]:grid-cols-2 max-sm:grid-cols-1">
          <label className="flex flex-col gap-2 text-[13px] font-medium text-ink-2">Search<SearchBox label="Search transactions" value={text} onChange={setText} placeholder="Ref #, account number or name" /></label>
          {sel("Type", type, setType, [["All", "All types"], ...Object.entries(TXN_LABEL)])}
          {sel("Status", status, setStatus, [["All", "All statuses"], ["PENDING", "Pending"], ["POSTED", "Posted"], ["SETTLED", "Settled"], ["FAILED", "Failed"], ["REVERSED", "Reversed"]])}
          {sel("Period", days, setDays, [["1", "Today"], ["7", "Last 7 days"], ["30", "Last 30 days"], ["90", "Last 90 days"], ["366", "Last year"]])}
        </div>
      </Card>
      <Card>
        {list.isLoading ? <SkeletonRows n={6} /> : list.isError ? <ErrorState error={list.error} retry={() => list.refetch()} /> : !rows.length ? <Empty icon={<Search size={22} />} title="No transactions match" body="Change the filters or widen the period." /> : (
          <Table head={["Ref", "Time", "Type", "From", "To", " Amount", ""]}>
            {rows.map((t) => (
              <tr key={t.txn_id} className={rowBtn} {...rowKeys(() => setParams({ open: String(t.txn_id) }))} aria-label={`Transaction ${t.txn_id}`}>
                <td className={cx(td, "mono text-xs text-ink-3")}>#{t.txn_id}</td><td className={cx(td, "text-ink-2")}>{when(t.created_at)}</td><td className={cx(td, "font-medium")}>{TXN_LABEL[t.txn_type]}</td>
                <td className={td}>{party(t.from_owner, t.from_kind, t.from_bank, t.from_account)}</td>
                <td className={td}>{t.dest_account_number ? `${t.dest_bank} •••• ${t.dest_account_number.slice(-4)}` : party(t.to_owner, t.to_kind, t.to_bank, t.to_account)}</td>
                <td className={cx(td, "text-right tnum font-semibold")}>{pkr(t.amount)}</td><td className={td}><StatusDot status={t.status === "FAILED" ? "REVERSED" : t.status} /></td>
              </tr>
            ))}
          </Table>
        )}
        {list.data && <Pager page={list.data.page} pages={list.data.pages} total={list.data.total} onPage={setPage} />}
      </Card>
      <TxnDrawer id={openId} onClose={() => setParams({})} />
    </>
  );
}

function TxnDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const q = useQuery({ queryKey: ["admin", "txn", id], enabled: !!id, queryFn: () => api.get<{ txn: Txn; lines: Line[] }>(`/admin/transactions/${id}`) });
  const t = q.data?.txn, lines = q.data?.lines ?? [];
  const deb = sum(lines.filter((l) => l.direction === "D").map((l) => l.amount));
  const cre = sum(lines.filter((l) => l.direction === "C").map((l) => l.amount));
  const ok = deb === cre;
  return (
    <Dialog open={!!id} onClose={onClose} label={`Transaction ${id}`} side>
      <div className="flex justify-between items-center mb-4"><span className="mono text-ink-3">#{id}{t && ` · ${fullDate(t.created_at)} ${time(t.created_at)}`}</span><CloseButton onClick={onClose} /></div>
      {q.isLoading ? <SkeletonRows n={3} /> : q.isError || !t ? <ErrorState error={q.error} /> : (
        <div className="flex flex-col gap-5">
          <div><div className="text-sm text-ink-3">{TXN_LABEL[t.txn_type]}</div><div className="tnum text-[36px]/[44px] font-semibold tracking-[-0.03em]">{pkr(t.amount)}</div><StatusDot status={t.status === "PENDING" ? "WAITING" : t.status === "FAILED" ? "REVERSED" : t.status} /></div>
          <div>
            <KV k="From" v={`${party(t.from_owner, t.from_kind, t.from_bank, t.from_account)} · ${t.from_bank} •••• ${t.from_account.slice(-4)}`} />
            <KV k="To" v={t.dest_account_number ? `${t.dest_bank} •••• ${t.dest_account_number.slice(-4)}` : `${party(t.to_owner, t.to_kind, t.to_bank, t.to_account)} · ${t.to_bank} •••• ${t.to_account.slice(-4)}`} />
            {t.failure_reason && <KV k="Failure reason" v={t.failure_reason} />}
            <KV k="Idempotency key" v={<span className="text-xs">{t.idempotency_key}</span>} mono />
          </div>
          <div>
            <div className="text-[13px] font-medium text-ink-3 mb-2">Ledger lines</div>
            <table className="w-full text-sm"><thead><tr className="text-xs text-ink-3 text-left"><th className="font-medium py-2">Entry</th><th className="font-medium py-2">Account</th><th className="font-medium py-2 text-right">Debit</th><th className="font-medium py-2 text-right">Credit</th></tr></thead>
              <tbody>{lines.map((l) => (
                <tr key={l.entry_id} className="border-t border-line"><td className="py-2.5 mono">{l.entry_id}</td><td className="py-2.5"><BankChip code={l.bank_code} /> {l.owner ? `•••• ${l.account_number.slice(-4)}` : l.account_kind.toLowerCase()}</td>
                  <td className="py-2.5 text-right tnum">{l.direction === "D" ? pkr(l.amount).replace("PKR ", "") : "—"}</td><td className="py-2.5 text-right tnum">{l.direction === "C" ? pkr(l.amount).replace("PKR ", "") : "—"}</td></tr>
              ))}</tbody></table>
          </div>
          <div className={cx("flex gap-2.5 items-center px-3.5 py-3 rounded-[14px] text-sm font-medium", ok ? "bg-credit-soft text-credit" : "bg-debit-soft text-debit")}>
            {ok ? <CheckCircle2 size={18} /> : <AlertTriangle size={18} />}{ok ? `Balanced · debits ${pkr(deb)} = credits ${pkr(cre)}` : `Imbalance · debits ${pkr(deb)} vs credits ${pkr(cre)}. Run reconciliation.`}
          </div>
        </div>
      )}
    </Dialog>
  );
}
