import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { AlertTriangle, CheckCircle2, RefreshCw, Undo2 } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { pkr, sum } from "../../lib/money";
import { when } from "../../lib/format";
import { BankChip, Button, Card, CardHead, ConfirmDialog, Empty, ErrorState, Field, KV, PageHead, SkeletonRows, StatusDot, TextInput, cx, useToast } from "../../components/ui";
import { Table, short, td } from "./common";

type P = { txn_id: number; created_at: string; amount: string; from_account: string; sender: string | null; from_bank: string; to_account: string; to_bank: string; dest_account_id: number | null; dest_status: string | null; dest_kind: string | null };
type H = { txn_id: number; created_at: string; settled_at: string | null; amount: string; status: string; from_account: string; from_bank: string; to_account: string; to_bank: string; failure_reason: string | null };
type RunRes = { settled: { transfers_settled: number; total_amount?: string; settlement_txn_id?: number }[]; problems: { txn_id: number; reason: string }[] };

const blockReason = (p: P) => !p.dest_account_id ? "Receiver not found" : p.dest_kind !== "CUSTOMER" ? "Receiver is not a customer account" : p.dest_status !== "ACTIVE" ? `Receiver ${p.dest_status?.toLowerCase()}` : null;

export default function Settlement() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["admin", "settlement"], queryFn: () => api.get<{ pending: P[]; history: H[] }>("/admin/settlement") });
  const [dlg, setDlg] = useState<"run" | P | null>(null);
  const [reason, setReason] = useState("Receiver account is frozen");
  const [last, setLast] = useState<RunRes | null>(null);
  const pending = q.data?.pending ?? [];
  const ready = pending.filter((p) => !blockReason(p));
  const blocked = pending.filter((p) => blockReason(p));

  const run = useMutation({
    mutationFn: () => api.post<RunRes>("/admin/settlement/run"),
    onSuccess: (r) => { setDlg(null); setLast(r); qc.invalidateQueries({ queryKey: ["admin"] }); const n = r.settled.reduce((a, s) => a + (s.transfers_settled || 0), 0); toast({ title: "Settlement finished", sub: `${n} settled · ${r.problems.length} still pending` }); },
  });
  const fail = useMutation({
    mutationFn: (p: P) => api.post<{ reversal_txn_id: number }>(`/admin/transfers/${p.txn_id}/fail`, { reason }),
    onSuccess: (r, p) => { setDlg(null); qc.invalidateQueries({ queryKey: ["admin"] }); toast({ title: `Transfer #${p.txn_id} refunded`, sub: `Reversal #${r.reversal_txn_id} posted` }); },
  });

  if (q.isError) return <><PageHead title="Settlement" /><Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card></>;
  return (
    <>
      <PageHead title="Settlement" sub="Inter-bank transfers waiting in clearing. Settling moves them bank to bank and credits the receivers."
        right={<Button size="lg" disabled={!pending.length} onClick={() => setDlg("run")}><RefreshCw size={18} />Run settlement</Button>} />
      <div className="flex gap-10 flex-wrap mb-6">
        {[["In clearing", pkr(sum(pending.map((p) => p.amount))), ""], ["Ready", String(ready.length), ""], ["Blocked", String(blocked.length), blocked.length ? "text-debit" : ""]].map(([k, v, c]) => (
          <div key={k}><div className="text-[13px] font-medium text-ink-3">{k}</div><div className={cx("tnum text-[32px]/10 font-semibold tracking-[-0.03em]", c)}>{q.isLoading ? "…" : v}</div></div>
        ))}
      </div>
      {last && (
        <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className="mb-6">
          <Card className="flex gap-4 items-center"><span className="size-11 rounded-full grid place-items-center bg-credit-soft text-credit"><CheckCircle2 size={20} /></span>
            <div className="flex-1"><b>Settlement finished</b><div className="text-sm text-ink-3">{last.settled.filter((s) => s.settlement_txn_id).map((s) => `${s.transfers_settled} transfer(s), ${pkr(s.total_amount ?? "0")}, posting #${s.settlement_txn_id}`).join(" · ") || "Nothing was ready."}{last.problems.length ? ` · ${last.problems.length} stay pending.` : ""}</div></div>
          </Card>
        </motion.div>
      )}
      <Card className="mb-6">
        <CardHead title="Pending inter-bank transfers" />
        {q.isLoading ? <SkeletonRows n={3} /> : !pending.length ? <Empty icon={<CheckCircle2 size={22} />} title="Nothing to settle" body="Every inter-bank transfer is settled." /> : pending.map((p) => {
          const why = blockReason(p);
          return (
            <div key={p.txn_id} className="grid grid-cols-[64px_minmax(0,1.2fr)_minmax(200px,1.6fr)_130px_170px] gap-4 items-center py-4 border-b border-line last:border-0 max-[1000px]:grid-cols-2">
              <span className="mono text-[13px] text-ink-3">#{p.txn_id}</span>
              <div><b className="block text-[15px]">{short(p.sender) || "Customer"}</b><span className="text-[13px] text-ink-3">to <span className="mono">•••• {p.to_account.slice(-4)}</span> · {when(p.created_at)}</span></div>
              <div className="flex items-center"><BankChip code={p.from_bank} /><div className={cx("lane flex-1 mx-3", why && "blocked")}><i /></div><BankChip code={p.to_bank} /></div>
              <b className="tnum text-right">{pkr(p.amount)}</b>
              <div className="flex flex-col items-end gap-1.5">{why ? <><StatusDot status="REJECTED" label={why} /><Button kind="secondary" size="sm" onClick={() => { setReason(why === "Receiver frozen" ? "Receiver account is frozen" : why); setDlg(p); }}><Undo2 size={16} />Refund</Button></> : <StatusDot status="" label="Ready" className="!text-credit" />}</div>
            </div>
          );
        })}
      </Card>
      <Card>
        <CardHead title="Recently settled or refunded" />
        <Table head={["Ref", "Sent", "From", "To", " Amount", ""]}>
          {(q.data?.history ?? []).map((h) => (
            <tr key={h.txn_id}><td className={cx(td, "mono text-xs text-ink-3")}>#{h.txn_id}</td><td className={cx(td, "text-ink-2")}>{when(h.created_at)}</td>
              <td className={td}>{h.from_bank} •••• {h.from_account.slice(-4)}</td><td className={td}>{h.to_bank} •••• {h.to_account.slice(-4)}</td>
              <td className={cx(td, "text-right tnum font-semibold")}>{pkr(h.amount)}</td><td className={td}>{h.status === "SETTLED" ? <span className="text-credit text-[13px] font-medium">Settled</span> : <StatusDot status="REVERSED" label="Refunded" />}</td></tr>
          ))}
        </Table>
      </Card>

      <ConfirmDialog open={dlg === "run"} onClose={() => { setDlg(null); run.reset(); }} title="Run settlement for all banks?" icon={<AlertTriangle size={22} />} confirm="Run settlement" loading={run.isPending} onConfirm={() => run.mutate()}
        body="Every pending inter-bank transfer in the system is processed, not only the ones on this page. This can't be undone.">
        <div className="mt-3"><KV k="Will settle" v={<span className="tnum">{ready.length} · {pkr(sum(ready.map((p) => p.amount)))}</span>} /><KV k="Will stay pending" v={<span className="tnum">{blocked.length} · {pkr(sum(blocked.map((p) => p.amount)))}</span>} /></div>
        {run.isError && <p role="alert" className="mt-3 text-sm text-debit">{(run.error as ApiError).message}</p>}
      </ConfirmDialog>
      {dlg && dlg !== "run" && (
        <ConfirmDialog open onClose={() => { setDlg(null); fail.reset(); }} title={`Refund transfer #${dlg.txn_id}?`} danger confirm="Refund sender" loading={fail.isPending} disabled={!reason.trim()} onConfirm={() => fail.mutate(dlg)}
          body={`${pkr(dlg.amount)} goes back to ${short(dlg.sender) || "the sender"} from the ${dlg.from_bank} clearing account as a reversal. They see "Failed, refunded".`}>
          <Field className="mt-4" label="Reason" htmlFor="ref-why"><TextInput id="ref-why" value={reason} maxLength={255} onChange={(e) => setReason(e.target.value)} /></Field>
          {fail.isError && <p role="alert" className="mt-3 text-sm text-debit">{(fail.error as ApiError).message}</p>}
        </ConfirmDialog>
      )}
    </>
  );
}
