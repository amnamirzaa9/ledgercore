import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Check, Scale } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { group4, pkr } from "../../lib/money";
import { when } from "../../lib/format";
import { BankChip, Button, Card, CardHead, ErrorState, KV, PageHead, Skel, cx, useToast } from "../../components/ui";
import { Table, td } from "./common";

type R = {
  runs: { recon_id: number; run_at: string; status: string; discrepancies: number }[];
  totals: { debits: string; credits: string; line_count: number };
  discrepancies: { account_id: number; account_number: string; account_kind: string; bank_code: string; cached_balance: string; ledger_balance: string; difference: string }[];
};

export default function Recon() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["admin", "recon"], queryFn: () => api.get<R>("/admin/recon") });
  const run = useMutation({
    mutationFn: () => api.post("/admin/recon/run"),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ["admin"] }); toast({ title: "Reconciliation saved" }); },
  });
  const d = q.data;
  const latest = d?.runs[0];
  const bad = latest ? latest.status !== "COMPLETED" : false;
  const deb = Number(d?.totals.debits ?? 0), cre = Number(d?.totals.credits ?? 0), max = Math.max(deb, cre, 1);

  if (q.isError) return <><PageHead title="Reconciliation" /><Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card></>;
  return (
    <>
      <PageHead title="Reconciliation" sub="Debits must equal credits, and every saved balance must match its ledger lines."
        right={<Button size="lg" loading={run.isPending} onClick={() => run.mutate()}>{run.isPending ? "Checking…" : <><Scale size={18} />Run now</>}</Button>} />
      {run.isError && <p role="alert" className="text-sm text-debit mb-4">{(run.error as ApiError).message}</p>}
      <Card className="p-8 mb-6" aria-live="polite">
        {!d ? <Skel className="h-[150px]" /> : (
          <>
            <div className="flex gap-5 items-center flex-wrap">
              <motion.span key={latest?.recon_id} initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} className={cx("size-16 rounded-full grid place-items-center", !latest ? "bg-surface-2 text-ink-2" : bad ? "bg-debit-soft text-debit" : "bg-credit-soft text-credit")}><Scale size={28} /></motion.span>
              <div className="flex-1"><div className={cx("text-[28px]/[34px] font-semibold tracking-[-0.02em]", !latest ? "" : bad ? "text-debit" : "text-credit")}>{!latest ? "Not checked yet" : bad ? "Books don't balance" : "Books balanced"}</div>
                <div className="text-sm text-ink-3">{latest ? `Run #${latest.recon_id} · ${when(latest.run_at)}` : "Run a check to save the first result."}</div></div>
            </div>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(260px,1fr))] gap-7 mt-7">
              {[["Total debits", d.totals.debits, deb, "var(--chart-out)"], ["Total credits", d.totals.credits, cre, "var(--chart-in)"]].map(([k, v, n, c], i) => (
                <div key={k as string}>
                  <div className="flex justify-between text-sm mb-2"><span className="text-ink-2">{k as string}</span><b className="tnum">{pkr(v as string)}</b></div>
                  <motion.div className="h-2 rounded-md origin-left" style={{ width: `${((n as number) / max) * 100}%`, background: c as string }} initial={{ scaleX: 0 }} animate={{ scaleX: 1, transition: { delay: i * 0.15, duration: 0.9 } }} />
                </div>
              ))}
            </div>
          </>
        )}
      </Card>
      <div className="grid grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] gap-6 max-[1100px]:grid-cols-1">
        <Card>
          <CardHead title="Accounts that don't match" sub={latest ? `Run #${latest.recon_id}` : undefined} />
          {!d ? <Skel className="h-24" /> : d.discrepancies.length === 0 ? (
            <div className="text-center py-9"><span className="size-12 rounded-full grid place-items-center bg-credit-soft text-credit mx-auto mb-2.5"><Check size={22} strokeWidth={2.5} /></span><b>Every saved balance matches the ledger</b></div>
          ) : (
            <>
              <Table head={["Account", "Bank", " Saved", " Ledger", " Difference"]}>
                {d.discrepancies.map((x) => (
                  <tr key={x.account_id}><td className={cx(td, "mono")}>{group4(x.account_number)}</td><td className={td}><BankChip code={x.bank_code} /></td>
                    <td className={cx(td, "text-right tnum")}>{pkr(x.cached_balance)}</td><td className={cx(td, "text-right tnum")}>{pkr(x.ledger_balance)}</td><td className={cx(td, "text-right tnum font-semibold text-debit")}>{pkr(x.difference)}</td></tr>
                ))}
              </Table>
              <p className="text-sm text-ink-2 mt-3.5">Stop manual changes and investigate. Ledger lines are never edited; corrections are reversals.</p>
            </>
          )}
        </Card>
        <Card>
          <CardHead title="Past runs" />
          {(d?.runs ?? []).map((r) => <KV key={r.recon_id} k={`#${r.recon_id} · ${when(r.run_at)}`} v={r.status === "COMPLETED" ? "Balanced" : <span className="text-debit">Problem found ({r.discrepancies})</span>} />)}
        </Card>
      </div>
    </>
  );
}
