import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { Check, Info } from "lucide-react";
import { api, ApiError, type Found } from "../../lib/api";
import { useActivity, useMyAccounts } from "../../lib/queries";
import { useIdempotencyKey } from "../../lib/idempotency";
import { group4, mask, parseAmount, pkr } from "../../lib/money";
import { ease } from "../../lib/motion";
import { bankCode, title } from "../../lib/format";
import { SuccessMoment } from "../../components/blocks";
import { AmountField, BankChip, Button, Card, Dialog, Empty, ErrorState, KV, PageHead, SkeletonRows, btnClass, cx, inputBox } from "../../components/ui";

type Result = { txn_id?: number; result?: string; kind: "intra" | "inter"; to_name: string; to_bank: string; amount: string; status?: string };

export default function Send() {
  const [params] = useSearchParams();
  const accounts = useMyAccounts();
  const activity = useActivity();
  const qc = useQueryClient();
  const idem = useIdempotencyKey();
  const mine = (accounts.data ?? []).filter((a) => a.status === "ACTIVE");
  const [fromId, setFromId] = useState<number | null>(null);
  const [to, setTo] = useState("");
  const [amount, setAmount] = useState("");
  const [stage, setStage] = useState<"details" | "review">("details");
  const [found, setFound] = useState<Found | null>(null);
  const [lookErr, setLookErr] = useState<string | null>(null);
  const [done, setDone] = useState<Result | null>(null);

  useEffect(() => { if (fromId == null && mine.length) setFromId(Number(params.get("from")) || mine[0].account_id); }, [mine, fromId, params]);
  const from = mine.find((a) => a.account_id === fromId);
  const digits = to.replace(/\D/g, "").slice(0, 16);

  // live lookup after the 16th digit (sp_find_account)
  useEffect(() => {
    setFound(null); setLookErr(null);
    if (digits.length !== 16) return;
    if (from && digits === from.account_number) { setLookErr("That is the account you are sending from."); return; }
    let live = true;
    const t = setTimeout(() => {
      api.get<Found>(`/lookup/${digits}`).then((f) => live && setFound(f)).catch((e: ApiError) => live && setLookErr(e.message === "No active customer account with that number" ? "No active account with this number. Frozen and closed accounts can't receive money." : e.message));
    }, 250);
    return () => { live = false; clearTimeout(t); };
  }, [digits, from]);

  const parsed = parseAmount(amount || "");
  const over = parsed && from ? Number(parsed) > Number(from.balance) : false;
  const amountErr = amount && !parsed ? "Use up to two decimals, more than 0." : over ? `Not enough money in this account. Available ${pkr(from!.balance)}` : null;
  const sameBank = found && from ? bankCode(from.bank_name) === found.bank_code : false;

  // A double-click fires twice before React re-renders the disabled button.
  // The idempotency key already stops a second posting in the database; this
  // ref also stops the second request so the user sees "Money sent", not a replay.
  const inFlight = useRef(false);
  const send = useMutation({
    mutationFn: () => api.post<Result>("/me/transfers", { from_id: fromId, to_number: digits, amount: parsed, key: idem.key }),
    onSuccess: (r) => { setDone(r); idem.reset(); qc.invalidateQueries({ queryKey: ["me"] }); },
    onSettled: () => { inFlight.current = false; },
  });
  const sendOnce = () => { if (inFlight.current) return; inFlight.current = true; send.mutate(); };

  const recents = useMemo(() => {
    const seen = new Map<string, string>();
    for (const r of activity.data ?? []) {
      const m = /^Sent to (\d{16}) \((\w+)\)$/.exec(r.title);
      if (m && !seen.has(m[1])) seen.set(m[1], m[2]);
    }
    return [...seen.entries()].slice(0, 4);
  }, [activity.data]);

  const reset = () => { setDone(null); setStage("details"); setAmount(""); send.reset(); };

  if (accounts.isLoading) return <><PageHead title="Send money" /><Card><SkeletonRows /></Card></>;
  if (accounts.isError) return <><PageHead title="Send money" /><Card><ErrorState error={accounts.error} retry={() => accounts.refetch()} /></Card></>;
  if (!mine.length) return <><PageHead title="Send money" /><Card><Empty title="No active account to send from" body="Open an account, or ask the bank to unfreeze one." action={<Link to="/open" className={btnClass()}>Open account</Link>} /></Card></>;

  return (
    <>
      <PageHead title="Send money" sub="To any LedgerCore account at HBL, MCB or UBL." />
      <div className={cx("grid gap-6 items-start", recents.length ? "grid-cols-[minmax(0,600px)_minmax(0,320px)] max-[1100px]:grid-cols-1" : "grid-cols-[minmax(0,600px)]")}>
        <Card className="p-7 overflow-hidden">
          <div className="flex gap-1.5 mb-6" aria-label={`Step ${stage === "details" ? 1 : 2} of 2`}>
            <i className="flex-1 h-[3px] rounded bg-primary" />
            <i className="flex-1 h-[3px] rounded bg-surface-3 overflow-hidden"><motion.i className="block h-full bg-primary origin-left" animate={{ scaleX: stage === "review" ? 1 : 0 }} transition={{ duration: 0.42, ease: ease.out }} /></i>
          </div>
          <AnimatePresence mode="wait" initial={false}>
            {stage === "details" ? (
              <motion.div key="d" className="flex flex-col gap-[22px]" initial={{ opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0, transition: { duration: 0.32, ease: ease.out } }} exit={{ opacity: 0, x: -24, transition: { duration: 0.18 } }}>
                <fieldset>
                  <legend className="text-[13px] font-medium text-ink-2 mb-2">From</legend>
                  <div className="flex flex-col gap-2.5">
                    {mine.map((a) => {
                      const on = a.account_id === fromId;
                      return (
                        <button key={a.account_id} type="button" aria-pressed={on} onClick={() => setFromId(a.account_id)}
                          className={cx("flex items-center gap-3.5 px-4 py-3.5 rounded-[16px] border bg-surface text-left transition-[border-color,box-shadow]", on ? "border-primary shadow-[0_0_0_4px_var(--primary-soft)]" : "border-line hover:border-control-border")}>
                          <span className={cx("size-[18px] rounded-full border-[1.5px] grid place-items-center shrink-0", on ? "border-primary" : "border-control-border")}>{on && <motion.span layoutId="radio" className="size-[9px] rounded-full bg-primary" />}</span>
                          <span className="flex-1 min-w-0"><b className="block text-[15px] font-semibold">{bankCode(a.bank_name)} {title(a.type_name)}</b><span className="mono text-[13px] text-ink-3">{mask(a.account_number)}</span></span>
                          <span className="tnum font-semibold">{pkr(a.balance)}</span>
                        </button>
                      );
                    })}
                  </div>
                </fieldset>
                <div>
                  <label htmlFor="to" className="block text-[13px] font-medium text-ink-2 mb-2">To account number</label>
                  <div className={inputBox(lookErr)}>
                    <input id="to" inputMode="numeric" autoComplete="off" placeholder="0000 0000 0000 0000" value={group4(to)} onChange={(e) => setTo(e.target.value.replace(/\D/g, "").slice(0, 16))}
                      aria-invalid={lookErr ? true : undefined} aria-describedby="to-help" className="mono flex-1 min-w-0 bg-transparent outline-none h-[46px] text-base tracking-[.08em] focus-visible:outline-none" />
                    <span className="tnum text-xs text-ink-3">{digits.length}/16</span>
                  </div>
                  <div id="to-help" aria-live="polite">
                    {found && (
                      <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-2.5 mt-2.5 text-sm font-medium">
                        <span className="size-[22px] rounded-full grid place-items-center bg-credit-soft text-credit"><Check size={12} strokeWidth={3} /></span>
                        {found.holder_name}<BankChip code={found.bank_code} /><span className="text-ink-3 font-normal">{sameBank ? "Same bank" : "Inter-bank"}</span>
                      </motion.div>
                    )}
                    {lookErr && <p role="alert" className="text-xs font-medium text-debit mt-2">{lookErr}</p>}
                  </div>
                </div>
                <AmountField id="amount" value={amount} onChange={setAmount} error={amountErr} hint={from ? `Available ${pkr(from.balance)}` : undefined} />
                <Button size="lg" full disabled={!found || !parsed || !!over} onClick={() => setStage("review")}>Continue</Button>
              </motion.div>
            ) : (
              <motion.div key="r" className="flex flex-col gap-5" initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0, transition: { duration: 0.32, ease: ease.out } }} exit={{ opacity: 0, x: 24, transition: { duration: 0.18 } }}>
                <div className="text-center py-2">
                  <div className="text-sm text-ink-3">You're sending</div>
                  <div className="tnum text-[48px]/[56px] font-semibold tracking-[-0.035em] max-sm:text-[38px]/[46px]">{pkr(parsed ?? "0")}</div>
                  <div className="text-sm text-ink-2">to {found?.holder_name}</div>
                </div>
                <div>
                  <KV k="To" v={`${found?.holder_name} · ${found?.bank_code} ${mask(digits)}`} />
                  <KV k="From" v={from ? `${bankCode(from.bank_name)} ${title(from.type_name)} ${mask(from.account_number)}` : ""} />
                  <KV k="Arrives" v={sameBank ? "Now" : "After the bank runs settlement"} />
                </div>
                {!sameBank && <div className="flex gap-2.5 p-3 rounded-[14px] bg-surface-2 text-[13px]/[18px] text-ink-2"><Info size={16} className="shrink-0 mt-px" />Leaves your account now. If the other bank can't credit it, the money comes back to you.</div>}
                {send.isError && <p role="alert" className="text-sm text-debit">{(send.error as ApiError).message}</p>}
                <div className="flex gap-2.5">
                  <Button kind="secondary" size="lg" onClick={() => { send.reset(); setStage("details"); }} disabled={send.isPending}>Back</Button>
                  <Button size="lg" className="flex-1" loading={send.isPending} onClick={sendOnce}>{send.isPending ? "Sending…" : "Confirm and send"}</Button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </Card>
        {recents.length > 0 && (
          <Card as="aside">
            <h2 className="text-lg font-semibold mb-2">Recent</h2>
            {recents.map(([no, bank]) => (
              <button key={no} type="button" onClick={() => { setTo(no); setStage("details"); }} className="w-[calc(100%+16px)] -mx-2 px-2 py-3 flex items-center gap-3 rounded-md hover:bg-surface-2 text-left">
                <span className="flex-1 mono text-sm">{mask(no)}</span><BankChip code={bank} />
              </button>
            ))}
          </Card>
        )}
      </div>

      <Dialog open={!!done} onClose={reset} label="Transfer result">
        {done && (
          <SuccessMoment
            tone={done.result === "REPLAYED" ? "info" : done.kind === "inter" ? "pending" : "ok"}
            heading={done.result === "REPLAYED" ? "Already sent" : done.kind === "inter" ? "On its way" : "Money sent"}
            sub={done.result === "REPLAYED" ? "This transfer went through the first time. We didn't send it again." : done.kind === "inter" ? "Arrives when the bank runs settlement." : undefined}
            amount={done.amount}
            rows={[["To", `${done.to_name} · ${done.to_bank} ${mask(digits)}`], ["From", from ? `${bankCode(from.bank_name)} ${mask(from.account_number)}` : ""], ["Reference", `#${done.txn_id ?? "—"}`]]}
            actions={<><Button kind="secondary" full onClick={reset}>Send another</Button><Link to="/" className={btnClass("primary", "md", true)}>Done</Link></>}
          />
        )}
      </Dialog>
    </>
  );
}
