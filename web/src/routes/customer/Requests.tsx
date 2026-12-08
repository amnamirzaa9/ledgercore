import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, ClipboardList, Clock3, Wallet } from "lucide-react";
import { api, ApiError, type MyRequest } from "../../lib/api";
import { useMyAccounts, useMyRequests, useTypes } from "../../lib/queries";
import { useIdempotencyKey } from "../../lib/idempotency";
import { mask, parseAmount, pkr } from "../../lib/money";
import { REQ_LABEL, bankCode, title, when } from "../../lib/format";
import { SuccessMoment } from "../../components/blocks";
import { AmountField, Button, Card, CardHead, ConfirmDialog, Dialog, Empty, ErrorState, Field, PageHead, Segmented, SkeletonRows, StatusDot, cx, inputBox, useToast } from "../../components/ui";

export default function Requests() {
  const [params] = useSearchParams();
  const accounts = useMyAccounts();
  const reqs = useMyRequests();
  const types = useTypes();
  const qc = useQueryClient();
  const toast = useToast();
  const idem = useIdempotencyKey();
  const active = (accounts.data ?? []).filter((a) => a.status === "ACTIVE");
  const [kind, setKind] = useState<"deposit" | "withdrawal">("deposit");
  const [acct, setAcct] = useState<number | null>(null);
  const [amount, setAmount] = useState("");
  const [done, setDone] = useState<{ id: number; amount: string } | null>(null);
  const [cancel, setCancel] = useState<MyRequest | null>(null);

  useEffect(() => { if (acct == null && active.length) setAcct(Number(params.get("account")) || active[0].account_id); }, [active, acct, params]);
  const a = active.find((x) => x.account_id === acct);
  const limit = types.data?.find((t) => t.type_name === a?.type_name)?.daily_limit;
  const parsed = parseAmount(amount || "");
  const amountErr = amount && !parsed ? "Use up to two decimals, more than 0." : null;
  const overLimit = kind === "withdrawal" && parsed && limit && Number(parsed) > Number(limit);

  const submit = useMutation({
    mutationFn: () => api.post<{ request_id: number }>(`/me/requests/${kind}`, { account_id: acct, amount: parsed, key: idem.key }),
    onSuccess: (r) => { setDone({ id: r.request_id, amount: parsed! }); idem.reset(); qc.invalidateQueries({ queryKey: ["me", "requests"] }); },
  });
  const doCancel = useMutation({
    mutationFn: (id: number) => api.del(`/me/requests/${id}`),
    onSuccess: (_r, id) => { setCancel(null); qc.invalidateQueries({ queryKey: ["me", "requests"] }); toast({ title: "Request cancelled", sub: `Request #${id}` }); },
  });

  const all = reqs.data ?? [];
  const pending = all.filter((r) => r.status === "PENDING");
  const past = all.filter((r) => r.status !== "PENDING");

  return (
    <>
      <PageHead title="Requests" sub="Cash in or out at the branch. The bank approves each request." />
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] gap-6 max-[1100px]:grid-cols-1 items-start">
        <Card className="p-7">
          <CardHead title="Request cash" />
          {accounts.isLoading ? <SkeletonRows n={2} /> : !active.length ? <Empty icon={<Wallet size={22} />} title="No active account" body="Open an account, or ask the bank to unfreeze one." /> : (
            <form className="flex flex-col gap-5" onSubmit={(e) => { e.preventDefault(); if (parsed && !submit.isPending) submit.mutate(); }}>
              <Segmented label="Kind" value={kind} onChange={(v) => { setKind(v); submit.reset(); }} options={[{ value: "deposit", label: "Deposit" }, { value: "withdrawal", label: "Withdraw" }]} />
              <Field label="Account" htmlFor="req-acct">
                <div className={inputBox()}>
                  <Wallet size={18} className="text-ink-3 shrink-0" aria-hidden="true" />
                  <select id="req-acct" value={acct ?? ""} onChange={(e) => setAcct(Number(e.target.value))} className="flex-1 bg-transparent outline-none h-[46px] appearance-none">
                    {active.map((x) => <option key={x.account_id} value={x.account_id}>{bankCode(x.bank_name)} {title(x.type_name)} {mask(x.account_number)} · {pkr(x.balance)}</option>)}
                  </select>
                  <ChevronDown size={16} className="text-ink-3" aria-hidden="true" />
                </div>
              </Field>
              <AmountField id="req-amount" value={amount} onChange={setAmount} error={amountErr}
                hint={kind === "deposit" ? "Bring the cash to the branch. The bank credits it once approved." :
                  overLimit ? `Over the daily withdrawal limit of ${pkr(limit!)}. The bank will decline it.` : limit ? `Daily withdrawal limit ${pkr(limit)}. The bank checks it again when approving.` : undefined} />
              {submit.isError && <p role="alert" className="text-sm text-debit">{(submit.error as ApiError).message}</p>}
              <Button type="submit" size="lg" full disabled={!parsed} loading={submit.isPending}>{submit.isPending ? "Sending request…" : `Send ${kind} request`}</Button>
            </form>
          )}
        </Card>
        <Card>
          <CardHead title="Your requests" />
          {reqs.isLoading ? <SkeletonRows n={3} /> : reqs.isError ? <ErrorState error={reqs.error} retry={() => reqs.refetch()} /> : (
            <>
              <div className="text-xs font-medium text-ink-3 pb-1">Waiting for the bank</div>
              <AnimatePresence initial={false}>
                {pending.map((r) => (
                  <motion.div key={r.request_id} layout exit={{ opacity: 0, height: 0, transition: { duration: 0.32, ease: [0.55, 0, 1, 0.45] } }} className="overflow-hidden">
                    <ReqRow r={r} action={<Button kind="ghost" size="sm" className="!text-debit" onClick={() => setCancel(r)}>Cancel</Button>} />
                  </motion.div>
                ))}
              </AnimatePresence>
              {!pending.length && <p className="text-sm text-ink-3 py-2">Nothing waiting.</p>}
              <div className="text-xs font-medium text-ink-3 pt-4 pb-1">Earlier</div>
              {past.length ? past.map((r) => <ReqRow key={r.request_id} r={r} />) : <Empty icon={<ClipboardList size={22} />} title="No requests yet" />}
            </>
          )}
        </Card>
      </div>

      <ConfirmDialog open={!!cancel} onClose={() => { setCancel(null); doCancel.reset(); }} title="Cancel this request?" confirm="Cancel request" danger
        body={cancel && `${REQ_LABEL[cancel.request_type]}${cancel.amount ? ` · ${pkr(cancel.amount)}` : ""} · ${mask(cancel.account_number)}`}
        loading={doCancel.isPending} onConfirm={() => cancel && doCancel.mutate(cancel.request_id)}>
        {doCancel.isError && <p role="alert" className="mt-3 text-sm text-debit">{(doCancel.error as ApiError).message}</p>}
      </ConfirmDialog>
      <Dialog open={!!done} onClose={() => { setDone(null); setAmount(""); }} label="Request sent">
        {done && <SuccessMoment tone="info" heading="Request sent" sub="The bank will review it. You'll see the result here." amount={done.amount}
          rows={[["Request", `${kind === "deposit" ? "Deposit" : "Withdrawal"} · #${done.id}`], ["Account", a ? `${bankCode(a.bank_name)} ${mask(a.account_number)}` : ""], ["Status", <StatusDot key="s" status="PENDING" />]]}
          actions={<Button full onClick={() => { setDone(null); setAmount(""); }}>Done</Button>} />}
      </Dialog>
    </>
  );
}

function ReqRow({ r, action }: { r: MyRequest; action?: React.ReactNode }) {
  const pending = r.status === "PENDING";
  return (
    <div className="flex items-start gap-3.5 py-3">
      <span className={cx("size-10 rounded-full grid place-items-center shrink-0", pending ? "bg-pending-soft text-pending" : "bg-surface-2 text-ink-2")}>{pending ? <Clock3 size={18} /> : <ClipboardList size={18} />}</span>
      <div className="flex-1 min-w-0">
        <b className="block text-[15px] font-semibold">{REQ_LABEL[r.request_type] ?? title(r.request_type)}</b>
        <span className="text-[13px] text-ink-3">{mask(r.account_number)} · {when(r.requested_at)}</span>
        {!pending && <div className="mt-1"><StatusDot status={r.status} /></div>}
        {r.reason && r.status === "REJECTED" && <p className="mt-1.5 px-2.5 py-2 rounded-[10px] bg-surface-2 text-[13px] text-ink-2">“{r.reason}”</p>}
      </div>
      <div className="flex flex-col items-end gap-1">{r.amount && <b className="tnum font-semibold">{pkr(r.amount)}</b>}{action}</div>
    </div>
  );
}
