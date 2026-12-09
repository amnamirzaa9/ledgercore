import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { Check, CheckCircle2, X } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { group4, paisa, pkr, sum } from "../../lib/money";
import { REQ_LABEL, title, when } from "../../lib/format";
import { SuccessHalo } from "../../components/blocks";
import { Button, Card, ConfirmDialog, Dialog, ErrorState, Field, KV, PageHead, Segmented, SkeletonRows, StatusDot, cx, useToast } from "../../components/ui";
import { Table, td, type Req } from "./common";

export default function Approvals() {
  const [tab, setTab] = useState<"waiting" | "history">("waiting");
  return (
    <>
      <PageHead title="Approvals" sub="Cash and account requests from customers, oldest first."
        right={<Segmented label="View" value={tab} onChange={setTab} options={[{ value: "waiting", label: "Waiting" }, { value: "history", label: "History" }]} />} />
      {tab === "waiting" ? <Queue /> : <History />}
    </>
  );
}

function Queue() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["admin", "requests", "PENDING"], queryFn: () => api.get<Req[]>("/admin/requests?status=PENDING") });
  const [cur, setCur] = useState<number | null>(null);
  const [dlg, setDlg] = useState<"approve" | "reject" | null>(null);
  const [why, setWhy] = useState("");
  const [whyErr, setWhyErr] = useState(false);
  const list = q.data ?? [];
  const r = list.find((x) => x.request_id === cur) ?? list[0];

  const review = useMutation({
    mutationFn: (v: { id: number; action: "APPROVE" | "REJECT"; reason?: string }) => api.post<{ status: string }>(`/admin/requests/${v.id}/review`, { action: v.action, reason: v.reason }),
    onSuccess: async (res, v) => {
      const who = r ? `${r.customer}${r.amount ? ` · ${pkr(r.amount)}` : ""}` : undefined;
      setDlg(null); setWhy(""); setCur(null);
      if (v.action === "APPROVE" && res.status === "REJECTED") {
        let reason: string | null | undefined;
        try {
          const hist = await api.get<Req[]>("/admin/requests?status=DONE");
          reason = hist.find((h) => h.request_id === v.id)?.reason;
        } catch {
          reason = undefined;
        }
        toast({
          title: `Request #${v.id} could not be approved`,
          sub: reason ? `Declined automatically: ${reason}` : "The database declined it. Refresh History for the reason.",
          tone: "bad",
        });
      } else toast({ title: `Request #${v.id} ${v.action === "APPROVE" ? "approved" : "rejected"}`, sub: who });
      qc.invalidateQueries({ queryKey: ["admin"] });
    },
  });

  if (q.isLoading) return <Card><SkeletonRows /></Card>;
  if (q.isError) return <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  if (!list.length) return (
    <Card className="text-center py-16"><SuccessHalo tone="ok" /><h2 className="text-lg font-semibold">All caught up</h2><p className="text-sm text-ink-2 mt-1">New requests appear here as customers send them.</p></Card>
  );

  const sign = r.request_type === "DEPOSIT" ? 1 : r.request_type === "WITHDRAWAL" ? -1 : 0;
  const after = r.amount ? (sign < 0 ? sum([r.balance, `-${r.amount}`]) : sum([r.balance, r.amount])) : r.balance;
  const checks: [boolean, string][] = r.request_type === "UNFREEZE_ACCOUNT" ? [[r.account_status === "FROZEN", r.account_status === "FROZEN" ? "Account is frozen, so it can be unfrozen" : `Account is ${r.account_status.toLowerCase()}`]]
    : r.request_type === "CLOSE_ACCOUNT" ? [[Number(r.balance) === 0, Number(r.balance) === 0 ? "Balance is zero" : `Balance is ${pkr(r.balance)}; it must be zero`]]
    : [[r.account_status === "ACTIVE", r.account_status === "ACTIVE" ? "Account is active" : `Account is ${r.account_status.toLowerCase()}`],
      ...(sign < 0 ? [[paisa(r.balance) >= paisa(r.amount), `Balance ${paisa(r.balance) >= paisa(r.amount) ? "covers" : "does not cover"} ${pkr(r.amount!)}`] as [boolean, string],
        [paisa(r.withdrawn_today) + paisa(r.amount) <= paisa(r.daily_limit), `Today's limit: ${pkr(r.withdrawn_today)} used of ${pkr(r.daily_limit)}`] as [boolean, string]] : [])];
  const effect = sign > 0 ? `${pkr(r.amount!)} is credited to ${r.customer} from the bank's cash account.` : sign < 0 ? `${pkr(r.amount!)} is paid out to ${r.customer} and debited from the account.`
    : r.request_type === "UNFREEZE_ACCOUNT" ? "The account becomes active again." : "The account is closed. This can't be undone.";

  return (
    <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)] gap-6 items-start max-[1000px]:grid-cols-1">
      <Card className="p-3">
        <div className="px-3 pt-2 pb-2.5 text-[13px] font-medium text-ink-3">{list.length} waiting</div>
        <AnimatePresence initial={false}>
          {list.map((x) => (
            <motion.button key={x.request_id} layout type="button" aria-pressed={x.request_id === r.request_id} onClick={() => setCur(x.request_id)}
              exit={{ opacity: 0, height: 0, transition: { duration: 0.32 } }}
              className={cx("w-full flex gap-3 items-center p-3 rounded-[16px] text-left transition-colors", x.request_id === r.request_id ? "bg-primary-soft" : "hover:bg-surface-2")}>
              <span className="size-[34px] rounded-full grid place-items-center text-xs font-semibold bg-surface-2 text-ink-2 shrink-0" aria-hidden="true">{x.customer.split(" ").map((w) => w[0]).slice(0, 2).join("")}</span>
              <span className="flex-1 min-w-0"><b className="block text-sm font-semibold">{REQ_LABEL[x.request_type]}</b><span className="text-[13px] text-ink-3 truncate block">{x.customer} · {when(x.requested_at)}</span></span>
              <b className="tnum text-sm font-semibold">{x.amount ? pkr(x.amount) : "—"}</b>
            </motion.button>
          ))}
        </AnimatePresence>
      </Card>
      <motion.div key={r.request_id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
        <Card className="p-7">
          <div className="text-[13px] text-ink-3">Request #{r.request_id} · {when(r.requested_at)}</div>
          <h2 className="text-[22px]/7 font-semibold mt-1">{REQ_LABEL[r.request_type]}</h2>
          {r.amount && <div className="tnum text-[40px]/[48px] font-semibold tracking-[-0.03em] mt-1.5 mb-4">{pkr(r.amount)}</div>}
          <div className={r.amount ? "" : "mt-4"}>
            <KV k="Customer" v={r.customer} /><KV k="Account" v={group4(r.account_number)} mono /><KV k="Bank · type" v={`${r.bank_code} · ${title(r.type_name)}`} />
            <KV k="Balance now" v={<span className="tnum">{pkr(r.balance)}</span>} />{r.amount && <KV k="After approval" v={<span className="tnum">{pkr(after)}</span>} />}
          </div>
          <div className="mt-4 px-4 py-3.5 rounded-[16px] bg-surface-2">
            {checks.map(([ok, t]) => (
              <div key={t} className="flex gap-2.5 items-center text-sm py-1.5">
                <span className={cx("size-[22px] rounded-full grid place-items-center shrink-0", ok ? "bg-credit-soft text-credit" : "bg-debit-soft text-debit")}>{ok ? <Check size={12} strokeWidth={3} /> : <X size={12} strokeWidth={3} />}</span>{t}
              </div>
            ))}
          </div>
          <p className="text-xs text-ink-3 mt-2">The database checks these again when you decide.</p>
          <div className="flex gap-2.5 mt-5">
            <Button kind="secondary" size="lg" className="flex-1" onClick={() => { setWhy(""); setWhyErr(false); setDlg("reject"); }}><X size={18} />Reject</Button>
            <Button size="lg" className="flex-1" onClick={() => setDlg("approve")}><Check size={18} />Approve</Button>
          </div>
        </Card>
      </motion.div>

      <ConfirmDialog open={dlg === "approve"} onClose={() => { setDlg(null); review.reset(); }} title={`Approve ${REQ_LABEL[r.request_type].toLowerCase()}?`} body={effect} confirm="Approve"
        icon={<CheckCircle2 size={22} />} loading={review.isPending} onConfirm={() => review.mutate({ id: r.request_id, action: "APPROVE" })}>
        {review.isError && <p role="alert" className="mt-3 text-sm text-debit">{(review.error as ApiError).message}</p>}
      </ConfirmDialog>
      <Dialog open={dlg === "reject"} onClose={() => { setDlg(null); review.reset(); }} label="Reject request">
        <h2 className="text-lg font-semibold">Reject request #{r.request_id}?</h2>
        <p className="text-sm text-ink-2 mt-1">{r.customer} sees your reason.</p>
        <Field className="mt-4" label="Reason" htmlFor="why" error={whyErr ? "Add a reason so the customer knows what to do." : null} hint="Up to 255 characters.">
          <textarea id="why" data-autofocus rows={3} maxLength={255} value={why} onChange={(e) => { setWhy(e.target.value); setWhyErr(false); }} placeholder="e.g. Cash not received at the branch"
            className={cx("w-full rounded-md border px-3.5 py-3 bg-surface resize-none outline-none focus:border-primary focus:shadow-[0_0_0_4px_var(--primary-soft)]", whyErr ? "border-debit" : "border-control-border")} />
        </Field>
        {review.isError && <p role="alert" className="mt-3 text-sm text-debit">{(review.error as ApiError).message}</p>}
        <div className="flex gap-2.5 mt-5">
          <Button kind="secondary" full onClick={() => setDlg(null)}>Cancel</Button>
          <Button kind="danger" full loading={review.isPending} onClick={() => { if (!why.trim()) return setWhyErr(true); review.mutate({ id: r.request_id, action: "REJECT", reason: why.trim() }); }}>Reject</Button>
        </div>
      </Dialog>
    </div>
  );
}

function History() {
  const q = useQuery({ queryKey: ["admin", "requests", "DONE"], queryFn: () => api.get<Req[]>("/admin/requests?status=DONE") });
  if (q.isLoading) return <Card><SkeletonRows /></Card>;
  if (q.isError) return <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  return (
    <Card>
      <Table head={["#", "Request", "Customer", " Amount", "Result", "Reviewed", "Reason"]}>
        {(q.data ?? []).map((r) => (
          <tr key={r.request_id}>
            <td className={cx(td, "mono text-xs text-ink-3")}>#{r.request_id}</td><td className={td}>{REQ_LABEL[r.request_type]}</td><td className={td}>{r.customer}</td>
            <td className={cx(td, "text-right tnum")}>{r.amount ? pkr(r.amount) : "—"}</td><td className={td}>{r.status === "APPROVED" ? "Approved" : <StatusDot status={r.status} />}</td>
            <td className={cx(td, "text-ink-2")}>{r.reviewed_at ? when(r.reviewed_at) : r.cancelled_at ? when(r.cancelled_at) : "—"}{r.reviewer && <div className="text-xs text-ink-3">{r.reviewer}</div>}</td>
            <td className={cx(td, "text-ink-2 whitespace-normal max-w-[260px]")}>{r.reason ?? "—"}</td>
          </tr>
        ))}
      </Table>
    </Card>
  );
}
