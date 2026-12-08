import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Printer, Search } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { useIdempotencyKey } from "../../lib/idempotency";
import { group4, mask, parseAmount, pkr } from "../../lib/money";
import { title } from "../../lib/format";
import { useAuth } from "../../components/shell";
import { SuccessMoment } from "../../components/blocks";
import { AmountField, Button, Card, CardHead, Dialog, PageHead, Segmented, cx, inputBox } from "../../components/ui";

type Found = { account_id: number; account_number: string; bank_code: string; bank_name: string; holder_name: string; balance: string; type_name: string; daily_limit: string };

export default function CashDesk() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const idem = useIdempotencyKey();
  const [no, setNo] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [mode, setMode] = useState<"deposit" | "withdraw">("deposit");
  const [amount, setAmount] = useState("");
  const [slip, setSlip] = useState<{ amount: string; balance: string; txn_id: number; mode: string } | null>(null);
  const digits = no.replace(/\D/g, "").slice(0, 16);

  const find = useMutation({ mutationFn: () => api.get<Found>(`/admin/cash/find/${digits}`), onSuccess: setFound });
  useEffect(() => { setFound(null); find.reset(); }, [digits]); // eslint-disable-line react-hooks/exhaustive-deps

  const parsed = parseAmount(amount || "");
  const over = mode === "withdraw" && found && parsed ? Number(parsed) > Number(found.balance) : false;
  const post = useMutation({
    mutationFn: () => api.post<{ txn_id: number; balance: string }>(`/admin/cash/${mode}`, { account_id: found!.account_id, amount: parsed, key: idem.key }),
    onSuccess: (r) => { setSlip({ amount: parsed!, balance: r.balance, txn_id: r.txn_id, mode }); idem.reset(); setFound({ ...found!, balance: r.balance }); qc.invalidateQueries({ queryKey: ["admin"] }); },
  });

  return (
    <>
      <PageHead title="Cash desk" sub="Cash a customer pays in or takes out at the counter." />
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] gap-6 items-start max-[1000px]:grid-cols-1">
        <Card className="p-7">
          <CardHead title="Find the account" />
          <form onSubmit={(e) => { e.preventDefault(); if (digits.length === 16) find.mutate(); }}>
            <label htmlFor="desk-no" className="block text-[13px] font-medium text-ink-2 mb-2">Account number</label>
            <div className="flex gap-2">
              <div className={cx(inputBox(find.isError), "flex-1")}>
                <input id="desk-no" inputMode="numeric" autoComplete="off" value={group4(no)} onChange={(e) => setNo(e.target.value.replace(/\D/g, "").slice(0, 16))} placeholder="0000 0000 0000 0000"
                  className="mono flex-1 min-w-0 bg-transparent outline-none h-[46px] text-base tracking-[.08em]" />
                <span className="tnum text-xs text-ink-3">{digits.length}/16</span>
              </div>
              <Button type="submit" kind="secondary" disabled={digits.length !== 16} loading={find.isPending}><Search size={18} />Find</Button>
            </div>
            {find.isError && <p role="alert" className="text-xs font-medium text-debit mt-2">{(find.error as ApiError).message}</p>}
          </form>
          {found && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-3.5 mt-[18px] p-4 rounded-[18px] bg-surface-2">
              <span className="size-12 rounded-full grid place-items-center text-sm font-semibold bg-surface text-ink-2" aria-hidden="true">{found.holder_name.split(" ").map((w) => w[0]).join("").slice(0, 2)}</span>
              <div className="flex-1 min-w-0"><b className="block">{found.holder_name}</b><span className="text-[13px] text-ink-3">{found.bank_name} · {title(found.type_name)}</span></div>
              <div className="text-right"><div className="text-xs text-ink-3">Balance</div><b className="tnum text-lg">{pkr(found.balance)}</b></div>
            </motion.div>
          )}
          <p className="text-[13px] text-ink-3 mt-3.5">Only active customer accounts can be found.</p>
        </Card>
        <Card className={cx("p-7 transition-opacity", !found && "opacity-50 pointer-events-none")} aria-disabled={!found}>
          <Segmented className="mb-5" label="Cash in or out" value={mode} onChange={(v) => { setMode(v); post.reset(); }} options={[{ value: "deposit", label: "Cash in" }, { value: "withdraw", label: "Cash out" }]} />
          <AmountField id="desk-amount" value={amount} onChange={setAmount} quick={["1,000", "5,000", "10,000", "25,000"]}
            error={amount && !parsed ? "Use up to two decimals, more than 0." : over ? `Not enough money in this account. Balance ${pkr(found!.balance)}` : null}
            hint={mode === "withdraw" ? `The database checks the balance and today's limit (${found ? pkr(found.daily_limit) : "—"}).` : "Count the cash before posting."} />
          {post.isError && <p role="alert" className="text-sm text-debit mt-3">{(post.error as ApiError).message}</p>}
          <Button size="lg" full className="mt-6" disabled={!found || !parsed || !!over} loading={post.isPending} onClick={() => !post.isPending && post.mutate()}>
            {post.isPending ? "Posting…" : `${mode === "deposit" ? "Deposit" : "Pay out"} ${pkr(parsed ?? "0")}`}
          </Button>
        </Card>
      </div>
      <Dialog open={!!slip} onClose={() => { setSlip(null); setAmount(""); }} label="Cash slip">
        {slip && found && (
          <SuccessMoment tone="ok" heading={slip.mode === "deposit" ? "Cash deposited" : "Cash paid out"} amount={slip.amount}
            rows={[["Customer", found.holder_name], ["Account", `${found.bank_code} ${mask(found.account_number)}`], ["New balance", pkr(slip.balance)], ["Reference", `#${slip.txn_id}`], ["Cashier", user.full_name]]}
            actions={<><Button kind="secondary" full onClick={() => window.print()}><Printer size={18} />Print slip</Button><Button full onClick={() => { setSlip(null); setAmount(""); setNo(""); }}>Next customer</Button></>} />
        )}
      </Dialog>
    </>
  );
}
