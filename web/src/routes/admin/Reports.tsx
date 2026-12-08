import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Download, Undo2 } from "lucide-react";
import { api } from "../../lib/api";
import { pkr, sum } from "../../lib/money";
import { fullDate } from "../../lib/format";
import { Bars } from "../../components/blocks";
import { BankChip, Button, Card, CardHead, ErrorState, PageHead, Segmented, Skel, cx } from "../../components/ui";
import { csvSafe } from "../customer/Activity";
import { Table, td } from "./common";

type Day = { day: string; n: number; deposits: string; withdrawals: string; intra: string; inter: string; reversals: string };
type Rep = { daily: Day[]; by_bank: { bank_code: string; bank_name: string; n: number; amount: string }[]; by_type: { txn_type: string; n: number; amount: string }[] };

export default function Reports() {
  const [days, setDays] = useState<"7" | "30" | "90">("30");
  const q = useQuery({ queryKey: ["admin", "reports", days], placeholderData: keepPreviousData, queryFn: () => api.get<Rep>(`/admin/reports?days=${days}`) });
  const d = q.data;
  const t = (k: string) => d?.by_type.find((x) => x.txn_type === k);
  const tiles = [
    ["Deposits", t("DEPOSIT"), <ArrowDownLeft key="i" size={20} />, "bg-credit-soft text-credit"],
    ["Withdrawals", t("WITHDRAWAL"), <ArrowUpRight key="o" size={20} />, "bg-surface-2 text-ink-2"],
    ["Transfers", { n: (t("INTRA_TRANSFER")?.n ?? 0) + (t("INTER_TRANSFER")?.n ?? 0), amount: sum([t("INTRA_TRANSFER")?.amount, t("INTER_TRANSFER")?.amount]) }, <ArrowLeftRight key="t" size={20} />, "bg-primary-soft text-primary"],
    ["Reversals", t("REVERSAL"), <Undo2 key="r" size={20} />, "bg-pending-soft text-pending"],
  ] as const;
  const csv = () => {
    if (!d) return;
    const rows = [["day", "count", "deposits", "withdrawals", "same_bank", "inter_bank", "reversals"], ...d.daily.map((x) => [x.day, x.n, x.deposits, x.withdrawals, x.intra, x.inter, x.reversals])];
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([rows.map((r) => r.map((v) => `"${csvSafe(String(v))}"`).join(",")).join("\n")], { type: "text/csv" })); a.download = `ledgercore-report-${days}d.csv`; a.click();
  };
  return (
    <>
      <PageHead title="Reports" sub="Volumes from the ledger, by day, type and bank. Settlement legs are left out."
        right={<><Segmented label="Period" value={days} onChange={setDays} options={[{ value: "7", label: "7 days" }, { value: "30", label: "30 days" }, { value: "90", label: "90 days" }]} /><Button kind="secondary" onClick={csv} disabled={!d}><Download size={18} />Export CSV</Button></>} />
      {q.isError ? <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card> : (
        <>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(min(220px,100%),1fr))] gap-4 mb-6">
            {tiles.map(([k, v, icon, cls]) => (
              <Card key={k} className="p-5"><div className="flex items-center gap-3 mb-3"><span className={cx("size-10 rounded-[12px] grid place-items-center", cls)}>{icon}</span><span className="text-sm font-medium text-ink-2">{k}</span></div>
                {!d ? <Skel className="h-7 w-32" /> : <><div className="tnum text-2xl font-semibold">{pkr(v?.amount ?? "0")}</div><div className="text-[13px] text-ink-3">{v?.n ?? 0} transaction{v?.n === 1 ? "" : "s"}</div></>}
              </Card>
            ))}
          </div>
          <div className="grid grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] gap-6 mb-6 max-[1100px]:grid-cols-1">
            <Card><CardHead title="Daily volume" />{!d ? <Skel className="h-[220px]" /> : !d.daily.length ? <p className="text-sm text-ink-3">No transactions in this period.</p> :
              <Bars key={days} highlightLast={false} fmt={(v) => pkr(v.toFixed(2))} data={d.daily.slice(-14).map((x) => ({ label: new Date(x.day).toLocaleDateString("en-GB", { day: "numeric", month: "short" }), value: Number(sum([x.deposits, x.withdrawals, x.intra, x.inter, x.reversals])) }))} />}</Card>
            <Card><CardHead title="Outgoing by bank" sub="Withdrawals and transfers sent" />
              {d?.by_bank.map((b) => <div key={b.bank_code} className="flex justify-between items-center gap-3 py-2.5 border-b border-line last:border-0 text-sm"><span className="flex items-center gap-2"><BankChip code={b.bank_code} />{b.bank_name}</span><span className="text-ink-3">{b.n}</span><b className="tnum">{pkr(b.amount)}</b></div>)}
            </Card>
          </div>
          <Card><CardHead title="Daily breakdown" />
            <Table head={["Day", " Txns", " Deposits", " Withdrawals", " Same-bank", " Inter-bank", " Reversals"]}>
              {(d?.daily ?? []).slice().reverse().map((x) => (
                <tr key={x.day}>{[fullDate(x.day), x.n, pkr(x.deposits), pkr(x.withdrawals), pkr(x.intra), pkr(x.inter), pkr(x.reversals)].map((v, i) => <td key={i} className={cx(td, i > 0 && "text-right tnum")}>{v}</td>)}</tr>
              ))}
            </Table>
          </Card>
        </>
      )}
    </>
  );
}
