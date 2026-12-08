import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { motion, useReducedMotion } from "motion/react";
import { Banknote, Landmark, Wallet } from "lucide-react";
import { api, ApiError, type MyAccount } from "../../lib/api";
import { useBanks, useMyAccounts, useTypes } from "../../lib/queries";
import { pkr } from "../../lib/money";
import { ease, spring } from "../../lib/motion";
import { title } from "../../lib/format";
import { useAuth } from "../../components/shell";
import { BankChip, Button, Card, ErrorState, Mark, PageHead, Skel, btnClass, cx } from "../../components/ui";

export default function OpenAccount() {
  const { user } = useAuth();
  const banks = useBanks();
  const types = useTypes();
  const mine = useMyAccounts();
  const qc = useQueryClient();
  const [bank, setBank] = useState<number | null>(null);
  const [type, setType] = useState<number | null>(null);
  const [opened, setOpened] = useState<MyAccount | null>(null);

  const open = useMutation({
    mutationFn: async () => {
      const before = new Set((mine.data ?? []).map((a) => a.account_id));
      const r = await api.post<{ account_id?: number }>("/me/accounts", { bank_id: bank, account_type_id: type });
      const list = await api.get<MyAccount[]>("/me/accounts");
      return list.find((a) => a.account_id === r.account_id) ?? list.find((a) => !before.has(a.account_id)) ?? list[list.length - 1];
    },
    onSuccess: (a) => { setOpened(a); qc.invalidateQueries({ queryKey: ["me", "accounts"] }); },
  });
  const b = banks.data?.find((x) => x.bank_id === bank), t = types.data?.find((x) => x.account_type_id === type);

  if (opened) return <Reveal a={opened} onAgain={() => { setOpened(null); setBank(null); setType(null); open.reset(); }} />;

  return (
    <>
      <PageHead title="Open an account" sub="Pick a bank and a type. Your account number is created right away." />
      {banks.isError ? <Card><ErrorState error={banks.error} retry={() => banks.refetch()} /></Card> : (
        <div className="max-w-[760px] flex flex-col gap-7">
          <section aria-labelledby="bank-h">
            <h2 id="bank-h" className="text-lg font-semibold mb-3">Bank</h2>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-3">
              {banks.isLoading ? [0, 1, 2].map((i) => <Skel key={i} className="h-[142px] rounded-lg" />) : banks.data!.map((x) => (
                <Tile key={x.bank_id} on={bank === x.bank_id} onClick={() => setBank(x.bank_id)} icon={<Landmark size={20} />} iconCls="bg-primary-soft text-primary">
                  <b className="block text-[15px] font-semibold">{x.bank_name}</b><span className="mt-1.5 inline-block"><BankChip code={x.bank_code} /></span>
                </Tile>
              ))}
            </div>
          </section>
          <section aria-labelledby="type-h">
            <h2 id="type-h" className="text-lg font-semibold mb-3">Type</h2>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(280px,1fr))] gap-3">
              {types.isLoading ? [0, 1].map((i) => <Skel key={i} className="h-[84px] rounded-lg" />) : types.data!.map((x) => (
                <Tile key={x.account_type_id} row on={type === x.account_type_id} onClick={() => setType(x.account_type_id)} icon={<Wallet size={20} />} iconCls="bg-surface-2 text-ink-2">
                  <b className="block text-[15px] font-semibold">{title(x.type_name)}</b><span className="text-[13px] text-ink-3">Daily withdrawal limit {pkr(x.daily_limit)}</span>
                </Tile>
              ))}
            </div>
          </section>
          {open.isError && <p role="alert" className="text-sm text-debit">{(open.error as ApiError).message}</p>}
          <div className="flex justify-end gap-2.5 flex-wrap">
            <Link to="/accounts" className={btnClass("secondary", "lg")}>Cancel</Link>
            <Button size="lg" disabled={!bank || !type || !user} loading={open.isPending} onClick={() => open.mutate()}>
              {open.isPending ? "Opening…" : b && t ? `Open ${b.bank_code} ${title(t.type_name).toLowerCase()}` : "Open account"}
            </Button>
          </div>
        </div>
      )}
    </>
  );
}

function Tile({ on, onClick, icon, iconCls, children, row }: { on: boolean; onClick: () => void; icon: React.ReactNode; iconCls: string; children: React.ReactNode; row?: boolean }) {
  return (
    <motion.button type="button" aria-pressed={on} onClick={onClick} whileHover={{ y: -2 }} transition={{ duration: 0.16 }}
      className={cx("flex gap-3.5 p-5 rounded-lg border bg-surface text-left transition-[border-color,box-shadow]", row ? "items-center" : "flex-col items-start",
        on ? "border-primary shadow-[0_0_0_4px_var(--primary-soft)]" : "border-line hover:shadow-raised")}>
      <span className={cx("size-11 rounded-full grid place-items-center shrink-0", iconCls)}>{icon}</span><span className="min-w-0">{children}</span>
    </motion.button>
  );
}

function Reveal({ a, onAgain }: { a: MyAccount; onAgain: () => void }) {
  const reduce = useReducedMotion();
  const last = a.account_number.slice(-4).split("");
  return (
    <div className="flex flex-col items-center gap-7 pt-10 pb-10 text-center" role="status" aria-live="polite">
      <motion.div className="relative w-[min(420px,100%)]" style={{ transformPerspective: 1000, transformOrigin: "50% 100%" }}
        initial={reduce ? { opacity: 0 } : { opacity: 0, rotateX: 60, y: 40 }} animate={{ opacity: 1, rotateX: 0, y: 0, transition: spring.soft }}>
        <div className="ink-surface rounded-xl p-7 min-h-[236px] flex flex-col justify-between text-left shadow-overlay">
          <div className="flex justify-between"><div><div className="font-semibold text-[17px]">{a.bank_name}</div><div className="text-[13px] text-hero-muted">{title(a.type_name)}</div></div><Mark variant="light" /></div>
          <div><div className="tnum text-[32px]/10 font-semibold tracking-[-0.02em]">{pkr(a.balance)}</div>
            <div className="mono text-[15px] text-hero-muted">•••• {last.map((d, i) => <motion.span key={i} className="inline-block" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0, transition: { delay: 1 + i * 0.06, duration: 0.3 } }}>{d}</motion.span>)}</div>
          </div>
        </div>
        {!reduce && <span className="absolute inset-0 rounded-xl overflow-hidden pointer-events-none" aria-hidden="true">
          <motion.span className="absolute -inset-y-[20%] left-0 w-[30%] bg-[linear-gradient(90deg,transparent,rgba(255,255,255,.22),transparent)] -skew-x-[18deg]"
            initial={{ x: "-120%" }} animate={{ x: "420%", transition: { delay: 0.7, duration: 0.9, ease: ease.inOut } }} />
        </span>}
      </motion.div>
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0, transition: { delay: 1.1, duration: 0.42 } }}>
        <h2 className="text-[26px]/8 font-semibold tracking-[-0.02em]">Account opened</h2>
        <p className="text-[15px] text-ink-2 mt-1">Add money with a deposit request, or receive a transfer.</p>
      </motion.div>
      <motion.div className="flex gap-2.5 flex-wrap justify-center" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0, transition: { delay: 1.25, duration: 0.42 } }}>
        <Link to={`/accounts/${a.account_id}`} className={btnClass("secondary", "lg")}>Go to account</Link>
        <Link to={`/requests?account=${a.account_id}`} className={btnClass("primary", "lg")}><Banknote size={18} />Request a deposit</Link>
      </motion.div>
      <button type="button" onClick={onAgain} className={btnClass("ghost", "sm")}>Open another</button>
    </div>
  );
}
