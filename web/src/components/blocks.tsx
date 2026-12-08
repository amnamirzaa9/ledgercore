import { useEffect, useMemo, useState, type ReactNode } from "react";
import { animate, motion, useReducedMotion } from "motion/react";
import { ArrowDownLeft, ArrowUpRight, Clock3, Snowflake, Undo2, Banknote } from "lucide-react";
import { cx, Mark, StatusDot } from "./ui";
import { mask, pkr } from "../lib/money";
import { ease, spring } from "../lib/motion";
import { bankCode, time, title } from "../lib/format";
import type { ActivityRow, MyAccount } from "../lib/api";

// motion@11 SVG typings reject pathLength targets; the runtime supports them.
const svgAnim = (o: object) => o as never;

/* ------------------------------------------------------------ count-up */
export function useCountUp(target: number, run = true, duration = 0.9) {
  const reduce = useReducedMotion();
  const [v, setV] = useState(run && !reduce ? 0 : target);
  useEffect(() => {
    if (!run || reduce) { setV(target); return; }
    const c = animate(0, target, { duration, ease: [0.25, 1, 0.5, 1], onUpdate: setV });
    return () => c.stop();
  }, [target, run, reduce, duration]);
  return v;
}
const fmt2 = new Intl.NumberFormat("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const CountMoney = ({ value, run = true, className }: { value: string; run?: boolean; className?: string }) => {
  const n = useCountUp(Number(value), run);
  return <span className={cx("tnum", className)}>PKR {fmt2.format(n)}</span>;
};

/* ----------------------------------------------------------- AccountCard */
export function AccountCard({ a, compact, selected, onClick, className }: { a: MyAccount; compact?: boolean; selected?: boolean; onClick?: () => void; className?: string }) {
  const Tag = onClick ? motion.button : motion.div;
  return (
    <Tag type={onClick ? "button" : undefined} onClick={onClick} whileHover={onClick ? { y: -3 } : undefined} transition={{ duration: 0.2 }}
      aria-pressed={onClick ? !!selected : undefined}
      className={cx("ink-surface rounded-xl flex flex-col justify-between text-left shadow-raised outline-offset-[3px]", compact ? "p-5 min-h-[150px]" : "p-[22px] min-h-[184px]",
        selected && "outline-2 outline-primary outline", a.status === "CLOSED" && "opacity-50", className)}>
      <div className="flex justify-between items-start gap-3">
        <div><div className="font-semibold text-[15px]">{a.bank_name}</div><div className="text-[13px] text-hero-muted">{title(a.type_name)}</div></div>
        <Mark size={26} variant="light" />
      </div>
      <div>
        <div className={cx("tnum font-semibold tracking-[-0.02em]", compact ? "text-[22px]/7" : "text-[26px]/8")}>{pkr(a.balance)}</div>
        <div className="mono text-[13px] text-hero-muted">{mask(a.account_number)}</div>
      </div>
      {a.status === "FROZEN" && (
        <span className="absolute inset-0 flex items-end justify-end p-5 bg-[color-mix(in_srgb,var(--frozen-soft)_55%,transparent)] backdrop-blur-[3px]">
          <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-frozen bg-surface px-2.5 py-1.5 rounded-full"><Snowflake size={14} />Frozen</span>
        </span>
      )}
    </Tag>
  );
}

/* --------------------------------------------------------------- TxnRow */
export function rowKind(r: ActivityRow): "in" | "out" | "pending" | "refund" {
  if (r.state === "On its way") return "pending";
  if (r.txn_type === "REVERSAL") return "refund";
  return r.direction === "C" ? "in" : "out";
}
export function TxnRow({ r, onClick, fresh }: { r: ActivityRow; onClick?: () => void; fresh?: boolean }) {
  const k = rowKind(r);
  const icon = { in: <ArrowDownLeft size={18} />, out: <ArrowUpRight size={18} />, pending: <Clock3 size={18} />, refund: <Undo2 size={18} /> }[k];
  const disc = { in: "bg-credit-soft text-credit", out: "bg-surface-2 text-ink-2", pending: "bg-pending-soft text-pending", refund: "bg-credit-soft text-credit" }[k];
  const exception = r.state === "On its way" ? <StatusDot status="WAITING" /> : r.state === "Failed, refunded" ? <StatusDot status="FAILED" /> : null;
  const cash = r.txn_type === "DEPOSIT" || r.txn_type === "WITHDRAWAL";
  return (
    <motion.button type="button" layout onClick={onClick}
      initial={fresh ? { backgroundColor: "var(--primary-soft)" } : false} animate={fresh ? { backgroundColor: "rgba(0,0,0,0)", transition: { duration: 1.6, delay: 0.4 } } : undefined}
      className="w-[calc(100%+16px)] -mx-2 px-2 py-3 flex items-center gap-3.5 rounded-md text-left hover:bg-surface-2 transition-colors">
      <span className={cx("size-10 rounded-full grid place-items-center shrink-0", disc)} aria-hidden="true">{cash ? <Banknote size={18} /> : icon}</span>
      <span className="flex-1 min-w-0">
        <b className="block text-[15px]/5 font-semibold truncate">{r.title}</b>
        {exception ?? <span className="text-[13px] text-ink-3">{bankless(r)} · {time(r.posted_at)}</span>}
      </span>
      <span className={cx("tnum font-semibold whitespace-nowrap", r.direction === "C" && "text-credit")}>{pkr(r.amount, r.direction === "C" ? "in" : "out")}</span>
    </motion.button>
  );
}
const bankless = (r: ActivityRow) => mask(r.my_account);

/* --------------------------------------------------------- SuccessMoment */
const BURST = Array.from({ length: 10 }, (_, i) => {
  const a = (2 * Math.PI * i) / 10 + 0.3, r = 58 + (i % 3) * 10;
  return { x: Math.cos(a) * r, y: Math.sin(a) * r, c: ["var(--credit)", "var(--primary)", "var(--pending)"][i % 3] };
});
export function SuccessHalo({ tone }: { tone: "ok" | "pending" | "info" }) {
  const reduce = useReducedMotion();
  const cls = { ok: "bg-credit-soft text-credit", pending: "bg-pending-soft text-pending", info: "bg-primary-soft text-primary" }[tone];
  return (
    <motion.div className={cx("relative size-[76px] rounded-full grid place-items-center mx-auto mb-[18px]", cls)}
      initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1, transition: { delay: 0.08, ...spring.soft } }}>
      {!reduce && <motion.span className="absolute inset-0 rounded-full border-2 border-current" initial={{ opacity: 0.6, scale: 1 }} animate={{ opacity: 0, scale: 1.7, transition: { delay: 0.3, duration: 0.9, ease: ease.out } }} />}
      {tone === "ok" && !reduce && BURST.map((b, i) => (
        <motion.span key={i} className="absolute size-1.5 rounded-full" style={{ background: b.c }} initial={{ x: 0, y: 0, opacity: 1, scale: 1 }}
          animate={{ x: b.x, y: b.y, opacity: 0, scale: 0.4, transition: { delay: 0.28, duration: 0.8, ease: ease.out } }} />
      ))}
      {tone === "ok" ? (
        <svg width="34" height="34" viewBox="0 0 32 32" fill="none" aria-hidden="true">
          <motion.path d="M8 17l5.5 5.5L24 11" stroke="currentColor" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round"
            initial={svgAnim({ pathLength: reduce ? 1 : 0 })} animate={svgAnim({ pathLength: 1, transition: { delay: 0.22, duration: 0.42, ease: ease.out } })} />
        </svg>
      ) : tone === "pending" ? <Clock3 size={32} strokeWidth={2} /> : <Clock3 size={32} strokeWidth={2} />}
    </motion.div>
  );
}
export function SuccessMoment({ tone, heading, sub, amount, rows, actions }: { tone: "ok" | "pending" | "info"; heading: string; sub?: ReactNode; amount?: string; rows: [ReactNode, ReactNode][]; actions: ReactNode }) {
  return (
    <div className="text-center" role="status" aria-live="polite">
      <SuccessHalo tone={tone} />
      <h2 className="text-lg/6 font-semibold">{heading}</h2>
      {sub && <p className="text-sm text-ink-2 mt-1">{sub}</p>}
      {amount && <div className="text-[40px]/[48px] font-semibold tracking-[-0.03em] mt-2 mb-5"><CountMoney value={amount} /></div>}
      <motion.div className="border-t border-dashed border-line text-left overflow-hidden" initial={{ height: 0, opacity: 0 }}
        animate={{ height: "auto", opacity: 1, transition: { delay: 0.42, duration: 0.5, ease: ease.out } }}>
        {rows.map(([k, v], i) => (
          <div key={i} className="flex justify-between gap-4 py-2.5 text-sm text-ink-2 border-b border-line last:border-0"><span>{k}</span><b className="font-medium text-ink text-right">{v}</b></div>
        ))}
      </motion.div>
      <div className="flex gap-2.5 mt-5">{actions}</div>
    </div>
  );
}

/* ---------------------------------------------------------------- Charts */
export function InOutChart({ rows, days }: { rows: ActivityRow[]; days: number }) {
  const { inn, out, labels } = useMemo(() => {
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const inn = Array(days).fill(0), out = Array(days).fill(0);
    for (const r of rows) {
      const d = new Date(r.posted_at); d.setHours(0, 0, 0, 0);
      const i = days - 1 - Math.round((today.getTime() - d.getTime()) / 86400000);
      if (i < 0 || i >= days) continue;
      (r.direction === "C" ? inn : out)[i] += Number(r.amount);
    }
    const lab = [0, Math.floor((days - 1) / 2), days - 1].map((i) => { const d = new Date(today); d.setDate(d.getDate() - (days - 1 - i)); return { i, t: d.toLocaleDateString("en-GB", { day: "numeric", month: "short" }) }; });
    return { inn, out, labels: lab };
  }, [rows, days]);
  const W = 640, H = 180, max = Math.max(1, ...inn, ...out);
  const path = (v: number[]) => {
    const pts = v.map((x, i) => [(i * W) / Math.max(1, v.length - 1), H - 8 - (x / max) * (H - 24)]);
    return pts.reduce((d, [x, y], i) => {
      if (!i) return `M${x},${y}`;
      const [x0, y0] = pts[i - 1], cxp = (x0 + x) / 2;
      return `${d} C${cxp},${y0} ${cxp},${y} ${x},${y}`;
    }, "");
  };
  const di = path(inn), dout = path(out);
  const total = (v: number[]) => v.reduce((a, b) => a + b, 0);
  return (
    <figure className="m-0">
      <svg viewBox={`0 0 ${W} ${H + 18}`} width="100%" height={H + 18} role="img" aria-label={`Money in and out, last ${days} days`} className="block overflow-visible">
        <defs><linearGradient id="gin" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="var(--chart-in)" stopOpacity=".22" /><stop offset="1" stopColor="var(--chart-in)" stopOpacity="0" /></linearGradient></defs>
        {[40, 90, 140].map((y) => <line key={y} x1="0" x2={W} y1={y} y2={y} stroke="var(--chart-grid)" />)}
        <motion.path d={`${di} L${W},${H} L0,${H} Z`} fill="url(#gin)" initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 0.5, duration: 0.8 } }} />
        <motion.path key={`i${days}`} d={di} fill="none" stroke="var(--chart-in)" strokeWidth={2.25} strokeLinecap="round" initial={svgAnim({ pathLength: 0 })} animate={svgAnim({ pathLength: 1, transition: { duration: 1.1, ease: ease.out } })} />
        <motion.path key={`o${days}`} d={dout} fill="none" stroke="var(--chart-out)" strokeWidth={2.25} strokeLinecap="round" initial={svgAnim({ pathLength: 0 })} animate={svgAnim({ pathLength: 1, transition: { delay: 0.3, duration: 1.1, ease: ease.out } })} />
        <g fontSize="11" fill="var(--ink-3)">{labels.map((l) => <text key={l.i} x={(l.i * W) / Math.max(1, days - 1)} y={H + 16} textAnchor={l.i === 0 ? "start" : l.i === days - 1 ? "end" : "middle"}>{l.t}</text>)}</g>
      </svg>
      <figcaption className="sr-only">In PKR {fmt2.format(total(inn))}, out PKR {fmt2.format(total(out))}.</figcaption>
    </figure>
  );
}

export function Bars({ data, highlightLast = true, fmt }: { data: { label: string; value: number; title?: string }[]; highlightLast?: boolean; fmt: (v: number) => string }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <div className="h-[220px] flex gap-3.5 items-stretch" role="img" aria-label={data.map((d) => `${d.label} ${fmt(d.value)}`).join(", ")}>
      {data.map((d, i) => (
        <div key={i} className="flex-1 flex flex-col items-center gap-2 min-w-0">
          <div className="flex-1 w-full flex items-end">
            <motion.div title={d.title ?? `${d.label} · ${fmt(d.value)}`} className={cx("w-full rounded-t-[10px] rounded-b-[4px]", highlightLast && i === data.length - 1 ? "bg-primary" : "bg-primary-soft")}
              style={{ height: `${Math.max(2, (d.value / max) * 100)}%`, transformOrigin: "bottom" }}
              initial={{ scaleY: 0 }} animate={{ scaleY: 1, transition: { delay: i * 0.03, duration: 0.6, ease: ease.out } }} />
          </div>
          <span className="text-xs text-ink-3 truncate max-w-full">{d.label}</span>
        </div>
      ))}
    </div>
  );
}

export const bankFrom = (name: string) => bankCode(name);
