import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { cx, TextInput } from "../../components/ui";

export type Txn = {
  txn_id: number; created_at: string; txn_type: string; status: string; amount: string; idempotency_key: string;
  from_account: string; from_kind: string; from_bank: string; from_owner: string | null;
  to_account: string; to_kind: string; to_bank: string; to_owner: string | null;
  dest_account_number: string | null; dest_bank: string | null; failure_reason: string | null; settled_at: string | null;
};
export type Req = {
  request_id: number; requested_at: string; reviewed_at: string | null; customer_id: number; customer: string; email: string;
  account_id: number; account_number: string; account_status: string; balance: string; bank_code: string; bank_name: string;
  type_name: string; daily_limit: string; request_type: string; amount: string | null; status: string; reason: string | null;
  txn_id: number | null; reviewer: string | null; cancelled_at: string | null; withdrawn_today: string;
};

export const short = (name: string | null) => {
  if (!name) return "";
  const p = name.trim().split(/\s+/);
  return p.length > 1 ? `${p[0]} ${p[p.length - 1][0]}.` : p[0];
};
export const party = (owner: string | null, kind: string, bank: string, acct: string) =>
  owner ? short(owner) : kind === "CUSTOMER" ? `•••• ${acct.slice(-4)}` : `${bank} ${kind.toLowerCase()}`;

export function Table({ head, children, className }: { head: ReactNode[]; children: ReactNode; className?: string }) {
  return (
    <div className={cx("overflow-x-auto -mx-1", className)}>
      <table className="w-full text-sm border-collapse min-w-[560px]">
        <thead><tr>{head.map((h, i) => <th key={i} className={cx("text-xs font-medium text-ink-3 text-left px-3 py-2.5 border-b border-line whitespace-nowrap", typeof h === "string" && h.startsWith(" ") && "text-right")}>{typeof h === "string" ? h.trim() : h}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export const td = "px-3 py-3.5 border-b border-line whitespace-nowrap";
export const rowBtn = "cursor-pointer hover:bg-surface-2 transition-colors focus-visible:outline-2 focus-visible:outline-primary";

export function Pager({ page, pages, total, onPage, label }: { page: number; pages: number; total?: number; onPage: (p: number) => void; label?: string }) {
  return (
    <div className="flex justify-between items-center mt-4 text-[13px] text-ink-3">
      <span>{label ?? (total != null ? `${total} result${total === 1 ? "" : "s"} · page ${page} of ${pages}` : `Page ${page} of ${pages}`)}</span>
      <div className="flex gap-1.5">
        <button type="button" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)} className="size-9 rounded-sm border border-line grid place-items-center disabled:opacity-40 hover:bg-surface-2"><ChevronLeft size={16} /></button>
        <button type="button" aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)} className="size-9 rounded-sm border border-line grid place-items-center disabled:opacity-40 hover:bg-surface-2"><ChevronRight size={16} /></button>
      </div>
    </div>
  );
}

export function SearchBox({ value, onChange, placeholder, label }: { value: string; onChange: (v: string) => void; placeholder: string; label: string }) {
  return <TextInput aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} icon={<Search size={18} />} />;
}

/** Activate a row with Enter/Space as well as a click. */
export const rowKeys = (fn: () => void) => ({ tabIndex: 0, onClick: fn, onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); } } });
