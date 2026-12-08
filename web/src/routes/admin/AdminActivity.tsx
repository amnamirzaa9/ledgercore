import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ClipboardList, RefreshCw, Scale, Undo2, XCircle } from "lucide-react";
import { api } from "../../lib/api";
import { pkr } from "../../lib/money";
import { when } from "../../lib/format";
import { Banner, Card, Empty, ErrorState, PageHead, Segmented, SkeletonRows, cx } from "../../components/ui";

type E = { at: string; kind: string; text: string; amount: string | null };
const look = (k: string) =>
  k === "REQUEST_SUBMITTED" ? [<ClipboardList key="a" size={14} />, "bg-pending-soft text-pending"] : k === "REQUEST_APPROVED" ? [<CheckCircle2 key="b" size={14} />, "bg-credit-soft text-credit"]
  : k.startsWith("REQUEST_") ? [<XCircle key="c" size={14} />, "bg-surface-2 text-ink-2"] : k === "SETTLED" ? [<RefreshCw key="d" size={14} />, "bg-primary-soft text-primary"]
  : k === "REVERSAL" ? [<Undo2 key="e" size={14} />, "bg-pending-soft text-pending"] : k === "RECON_UNBALANCED" ? [<Scale key="f" size={14} />, "bg-debit-soft text-debit"] : [<Scale key="g" size={14} />, "bg-credit-soft text-credit"];

export default function AdminActivity() {
  const [f, setF] = useState<"all" | "REQUEST" | "SETTLED" | "REVERSAL" | "RECON">("all");
  const q = useQuery({ queryKey: ["admin", "activity"], queryFn: () => api.get<E[]>("/admin/activity?limit=150") });
  const rows = (q.data ?? []).filter((e) => f === "all" || e.kind.startsWith(f));
  return (
    <>
      <PageHead title="Activity" sub="Operational events recorded by the ledger and the request workflow." />
      <div className="mb-6"><Banner tone="pending" icon={<ClipboardList size={18} />}><b className="font-semibold">Derived activity, not a full audit trail.</b> Built from requests, transfers, reversals and reconciliation runs. Admin page views are not recorded.</Banner></div>
      <Card>
        <div className="mb-4 overflow-x-auto"><Segmented label="Filter" value={f} onChange={setF} options={[{ value: "all", label: "All" }, { value: "REQUEST", label: "Requests" }, { value: "SETTLED", label: "Settlements" }, { value: "REVERSAL", label: "Reversals" }, { value: "RECON", label: "Reconciliation" }]} /></div>
        {q.isLoading ? <SkeletonRows /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : !rows.length ? <Empty title="Nothing here yet" /> : rows.map((e, i) => {
          const [icon, cls] = look(e.kind);
          return (
            <div key={i} className="flex gap-3">
              <div className="flex flex-col items-center"><span className={cx("size-7 rounded-full grid place-items-center shrink-0", cls as string)}>{icon}</span>{i < rows.length - 1 && <span className="w-0.5 flex-1 bg-line my-1" />}</div>
              <div className="pb-4"><div className="text-sm font-medium">{e.text}</div><div className="text-[13px] text-ink-3">{when(e.at)}{e.amount && <> · <span className="tnum">{pkr(e.amount)}</span></>}</div></div>
            </div>
          );
        })}
      </Card>
    </>
  );
}
