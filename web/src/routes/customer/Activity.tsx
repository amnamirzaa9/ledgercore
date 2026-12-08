import { useMemo, useState } from "react";
import { Download, Search } from "lucide-react";
import type { ActivityRow } from "../../lib/api";
import { useActivity } from "../../lib/queries";
import { mask, pkr } from "../../lib/money";
import { TXN_LABEL, fullDate, time } from "../../lib/format";
import { TxnRow, rowKind } from "../../components/blocks";
import { Button, Card, CloseButton, Dialog, Empty, ErrorState, KV, PageHead, Segmented, SkeletonRows, StatusDot, TextInput } from "../../components/ui";
import { groupByDay } from "./Home";

type F = "all" | "in" | "out" | "pending";

export default function Activity() {
  const q = useActivity();
  const [f, setF] = useState<F>("all");
  const [text, setText] = useState("");
  const [open, setOpen] = useState<ActivityRow | null>(null);
  const rows = useMemo(() => (q.data ?? []).filter((r) => {
    const k = rowKind(r);
    const ok = f === "all" || (f === "pending" ? k === "pending" : f === "in" ? r.direction === "C" : r.direction === "D");
    const t = text.trim().toLowerCase();
    return ok && (!t || `${r.title} ${r.my_account} #${r.txn_id}`.toLowerCase().includes(t));
  }), [q.data, f, text]);

  return (
    <>
      <PageHead title="Activity" sub="Every movement across your accounts." right={<Button kind="secondary" onClick={() => exportCsv(rows)} disabled={!rows.length}><Download size={18} />Export</Button>} />
      <Card>
        <div className="flex gap-3 flex-wrap items-center mb-2">
          <div className="flex-[1_1_260px]"><TextInput aria-label="Search activity" placeholder="Search people, accounts, references" value={text} onChange={(e) => setText(e.target.value)} icon={<Search size={18} />} /></div>
          <Segmented label="Filter" value={f} onChange={setF} options={[{ value: "all", label: "All" }, { value: "in", label: "In" }, { value: "out", label: "Out" }, { value: "pending", label: "Pending" }]} />
        </div>
        {q.isLoading ? <SkeletonRows n={6} /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> :
          rows.length === 0 ? <Empty icon={<Search size={22} />} title="Nothing matches" body="Try another filter or search." /> :
          groupByDay(rows).map(([d, rs]) => (
            <div key={d}><div className="text-xs font-medium text-ink-3 pt-3.5 pb-1">{d}</div>{rs.map((r) => <TxnRow key={r.entry_id} r={r} onClick={() => setOpen(r)} />)}</div>
          ))}
      </Card>
      <TxnDialog row={open} onClose={() => setOpen(null)} />
    </>
  );
}

export function TxnDialog({ row, onClose }: { row: ActivityRow | null; onClose: () => void }) {
  const r = row;
  return (
    <Dialog open={!!r} onClose={onClose} label="Transaction details">
      {r && (
        <>
          <div className="flex justify-between items-center"><span className="text-sm text-ink-3">{r.title}</span><CloseButton onClick={onClose} /></div>
          <div className={`tnum text-[36px]/[44px] font-semibold tracking-[-0.03em] my-2 ${r.direction === "C" ? "text-credit" : ""}`}>{pkr(r.amount, r.direction === "C" ? "in" : "out")}</div>
          {r.state === "On its way" && <StatusDot status="WAITING" />}
          {r.state === "Failed, refunded" && <StatusDot status="FAILED" />}
          <div className="mt-3.5">
            <KV k="Type" v={TXN_LABEL[r.txn_type] ?? r.txn_type} />
            <KV k="Your account" v={mask(r.my_account)} mono />
            <KV k="When" v={`${fullDate(r.posted_at)}, ${time(r.posted_at)}`} />
            <KV k="Reference" v={`#${r.txn_id}`} mono />
          </div>
          {r.state === "On its way" && <p className="text-[13px]/[18px] text-ink-2 mt-4">The money has left your account and arrives when the bank runs settlement. If the other bank can't credit it, it comes back to you.</p>}
          {r.state === "Failed, refunded" && <p className="text-[13px]/[18px] text-ink-2 mt-4">The receiving bank couldn't credit the account, so the money was returned to you.</p>}
        </>
      )}
    </Dialog>
  );
}

/** CSV with formula-looking cells neutralised (QA: CSV injection stays fixed). */
function safe(v: string) { const s = String(v ?? ""); return /^[=+\-@\t\r]/.test(s) ? `'${s}` : s; }
function exportCsv(rows: ActivityRow[]) {
  const head = ["date", "reference", "description", "account", "direction", "amount", "status"];
  const lines = rows.map((r) => [r.posted_at, r.txn_id, r.title, r.my_account, r.direction === "C" ? "in" : "out", r.amount, r.state]
    .map((v) => `"${safe(String(v)).replace(/"/g, '""')}"`).join(","));
  const blob = new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "ledgercore-activity.csv"; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export { safe as csvSafe };
