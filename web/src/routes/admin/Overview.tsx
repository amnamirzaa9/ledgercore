import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { CheckCircle2, ChevronRight, RefreshCw, Scale } from "lucide-react";
import { api } from "../../lib/api";
import { pkr } from "../../lib/money";
import { TXN_LABEL, when } from "../../lib/format";
import { Bars } from "../../components/blocks";
import { Card, CardHead, ErrorState, PageHead, Segmented, Skel, StatusDot, btnClass, cx } from "../../components/ui";
import { item, page as pageV } from "../../lib/motion";
import { Table, party, rowBtn, rowKeys, td, type Txn } from "./common";

type Ov = {
  totals: { customers: number; accounts: number; frozen: number; customer_balances: string; pending_transfers: number; pending_amount: string; pending_requests: number; oldest_request: string | null; today: number; today_amount: string };
  volume: { day: string; n: number; amount: string }[]; by_type: { txn_type: string; n: number; amount: string }[]; latest: Txn[];
  last_recon: { recon_id: number; run_at: string; status: string; discrepancies: number } | null; today: string;
};
const ago = (iso: string | null) => {
  if (!iso) return "";
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  return m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
};

export default function Overview() {
  const [metric, setMetric] = useState<"amount" | "count">("amount");
  const q = useQuery({ queryKey: ["admin", "overview", 7], queryFn: () => api.get<Ov>("/admin/overview?days=7") });
  const nav = useNavigate();
  const d = q.data;
  if (q.isError) return <><PageHead title="Today" /><Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card></>;
  const balanced = d?.last_recon?.status === "COMPLETED";
  const tiles = d ? [
    { to: "/admin/approvals", icon: <CheckCircle2 size={20} />, cls: "bg-pending-soft text-pending", t: "Approvals waiting", v: String(d.totals.pending_requests), s: d.totals.pending_requests ? `Oldest submitted ${ago(d.totals.oldest_request)}` : "Nothing waiting" },
    { to: "/admin/settlement", icon: <RefreshCw size={20} />, cls: "bg-primary-soft text-primary", t: "Inter-bank to settle", v: String(d.totals.pending_transfers), s: `${pkr(d.totals.pending_amount)} in clearing` },
    { to: "/admin/reconciliation", icon: <Scale size={20} />, cls: balanced ? "bg-credit-soft text-credit" : "bg-debit-soft text-debit", t: "Books",
      v: !d.last_recon ? "Not checked" : balanced ? "Balanced" : "Problem found", s: d.last_recon ? `Last checked ${ago(d.last_recon.run_at)}` : "Run reconciliation", tone: !d.last_recon ? "" : balanced ? "text-credit" : "text-debit" },
  ] : [];
  const maxType = Math.max(1, ...(d?.by_type ?? []).map((x) => Number(x.amount)));
  return (
    <motion.div variants={pageV} initial="hidden" animate="show">
      <PageHead title="Today" sub={new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}
        right={<Link to="/admin/reconciliation" className={btnClass("secondary")}><Scale size={18} />Run reconciliation</Link>} />
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(280px,100%),1fr))] gap-6 mb-6">
        {!d ? [0, 1, 2].map((i) => <Skel key={i} className="h-[200px] rounded-lg" />) : tiles.map((t) => (
          <motion.div key={t.to} variants={item} whileHover={{ y: -2 }}>
            <Link to={t.to} className="flex flex-col gap-[18px] bg-surface border border-line rounded-lg shadow-card hover:shadow-raised transition-shadow p-6">
              <div className="flex justify-between items-center"><span className={cx("size-11 rounded-full grid place-items-center", t.cls)}>{t.icon}</span><ChevronRight size={18} className="text-ink-3" /></div>
              <div><div className="text-sm font-medium text-ink-3">{t.t}</div><div className={cx("tnum text-[36px]/[44px] font-semibold tracking-[-0.03em]", t.tone)}>{t.v}</div><div className="text-[13px] text-ink-3">{t.s}</div></div>
            </Link>
          </motion.div>
        ))}
      </div>
      <div className="grid grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)] gap-6 mb-6 max-[1100px]:grid-cols-1">
        <motion.div variants={item}><Card>
          <CardHead title="Volume, last 7 days" sub="Customer-facing transactions. Settlement legs are left out so nothing is counted twice."
            right={<Segmented label="Measure" value={metric} onChange={setMetric} options={[{ value: "amount", label: "Amount" }, { value: "count", label: "Count" }]} />} />
          {!d ? <Skel className="h-[220px]" /> : <Bars key={metric} fmt={(v) => (metric === "amount" ? pkr(v.toFixed(2)) : `${v} txns`)}
            data={d.volume.map((v) => ({ label: new Date(v.day).toLocaleDateString("en-GB", { weekday: "short" }), value: metric === "amount" ? Number(v.amount) : v.n }))} />}
        </Card></motion.div>
        <motion.div variants={item}><Card>
          <CardHead title="By type, 30 days" />
          {!d ? <Skel className="h-[200px]" /> : d.by_type.length === 0 ? <p className="text-sm text-ink-3">No transactions yet.</p> : d.by_type.map((x, i) => (
            <div key={x.txn_type} className="mb-3.5">
              <div className="flex justify-between text-sm mb-1.5"><span>{TXN_LABEL[x.txn_type]} <span className="text-ink-3">· {x.n}</span></span><b className="tnum font-semibold">{pkr(x.amount)}</b></div>
              <div className="h-1.5 rounded-md bg-surface-2 overflow-hidden"><motion.div className="h-full rounded-md origin-left" style={{ width: `${Math.max(1.5, (Number(x.amount) / maxType) * 100)}%`, background: { DEPOSIT: "var(--credit)", WITHDRAWAL: "var(--ink-3)", REVERSAL: "var(--pending)" }[x.txn_type] ?? "var(--primary)" }}
                initial={{ scaleX: 0 }} animate={{ scaleX: 1, transition: { delay: i * 0.1, duration: 0.8 } }} /></div>
            </div>
          ))}
        </Card></motion.div>
      </div>
      <motion.div variants={item}><Card>
        <CardHead title="Latest transactions" right={<Link to="/admin/transactions" className={btnClass("ghost", "sm")}>All transactions<ChevronRight size={14} /></Link>} />
        {!d ? <Skel className="h-[260px]" /> : (
          <Table head={["Ref", "Type", "Between", " Amount", ""]}>
            {d.latest.map((t) => (
              <tr key={t.txn_id} className={rowBtn} {...rowKeys(() => nav(`/admin/transactions?open=${t.txn_id}`))}>
                <td className={cx(td, "mono text-xs text-ink-3")}>#{t.txn_id}</td>
                <td className={cx(td, "font-medium")}>{TXN_LABEL[t.txn_type]}<div className="text-xs text-ink-3 font-normal">{when(t.created_at)}</div></td>
                <td className={cx(td, "text-ink-2")}>{party(t.from_owner, t.from_kind, t.from_bank, t.from_account)} → {t.dest_account_number ? `${t.dest_bank} •••• ${t.dest_account_number.slice(-4)}` : party(t.to_owner, t.to_kind, t.to_bank, t.to_account)}</td>
                <td className={cx(td, "text-right tnum font-semibold")}>{pkr(t.amount)}</td>
                <td className={td}><StatusDot status={t.status === "FAILED" ? "REVERSED" : t.status} /></td>
              </tr>
            ))}
          </Table>
        )}
      </Card></motion.div>
    </motion.div>
  );
}
