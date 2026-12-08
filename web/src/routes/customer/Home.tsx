import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { ArrowDownLeft, ArrowUpRight, Banknote, ChevronRight, Clock3, Eye, EyeOff, Plus, Wallet } from "lucide-react";
import { api, type ActivityRow } from "../../lib/api";
import { useActivity, useMyAccounts, useMyRequests } from "../../lib/queries";
import { pkr, sum, mask } from "../../lib/money";
import { dayLabel, REQ_LABEL, when } from "../../lib/format";
import { useAuth } from "../../components/shell";
import { AccountCard, CountMoney, InOutChart, TxnRow } from "../../components/blocks";
import { Banner, Button, Card, CardHead, Empty, ErrorState, PageHead, Segmented, Skel, SkeletonRows, btnClass, cx } from "../../components/ui";
import { TxnDialog } from "./Activity";
import { page as pageV, item } from "../../lib/motion";

const greet = () => { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; };
let countedOnce = false; // balance counts up once per session (Motion spec)

export default function Home() {
  const { user } = useAuth();
  const accounts = useMyAccounts();
  const activity = useActivity();
  const requests = useMyRequests();
  const qc = useQueryClient();
  const [hide, setHide] = useState(false);
  const [days, setDays] = useState<"7" | "30">("30");
  const [open, setOpen] = useState<ActivityRow | null>(null);
  const [run] = useState(() => { const r = !countedOnce; countedOnce = true; return r; });

  const seen = useMutation({ mutationFn: () => api.post("/me/activity/seen"), onSuccess: () => qc.invalidateQueries({ queryKey: ["me", "activity"] }) });
  const live = (accounts.data ?? []).filter((a) => a.status !== "CLOSED");
  const total = sum(live.map((a) => a.balance));
  const rows = activity.data ?? [];
  const incoming = rows.filter((r) => r.is_new && r.direction === "C" && r.status !== "PENDING");
  const since = Date.now() - 30 * 86400000;
  const last30 = rows.filter((r) => new Date(r.posted_at).getTime() >= since);
  const in30 = sum(last30.filter((r) => r.direction === "C").map((r) => r.amount));
  const out30 = sum(last30.filter((r) => r.direction === "D").map((r) => r.amount));
  const pending = (requests.data ?? []).filter((r) => r.status === "PENDING");
  const groups = useMemo(() => groupByDay(rows.slice(0, 6)), [rows]);

  if (accounts.isError) return <><PageHead title={`${greet()}, ${user.full_name.split(" ")[0]}`} /><Card><ErrorState error={accounts.error} retry={() => accounts.refetch()} /></Card></>;

  return (
    <motion.div variants={pageV} initial="hidden" animate="show">
      <PageHead title={`${greet()}, ${user.full_name.split(" ")[0]}`} sub={new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })} />
      {incoming.length > 0 && (
        <div className="mb-6">
          <Banner tone="credit" icon={<ArrowDownLeft size={18} />} action={<Button kind="ghost" size="sm" onClick={() => seen.mutate()} loading={seen.isPending}>Mark as read</Button>}>
            {incoming.length === 1 ? <><b className="font-semibold">{incoming[0].title}</b> · <b className="tnum font-semibold text-credit">{pkr(incoming[0].amount)}</b></> : <><b className="font-semibold">{incoming.length} new payments</b> came in</>}
          </Banner>
        </div>
      )}

      {accounts.isSuccess && live.length === 0 ? (
        <Card><Empty icon={<Wallet size={22} />} title="Open your first account" body="Pick a bank and a type. It takes a few seconds." action={<Link to="/open" className={btnClass("primary")}>Open account</Link>} /></Card>
      ) : (
        <div className="grid grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)] gap-6 max-[1100px]:grid-cols-1">
          <div className="flex flex-col gap-6 min-w-0">
            <motion.section variants={item} className="ink-surface rounded-xl p-8 max-sm:p-6 shadow-raised" aria-label="Total balance">
              <div className="text-[13px] font-medium text-hero-muted flex items-center gap-2">Total balance · {live.length} account{live.length === 1 ? "" : "s"}
                <button type="button" onClick={() => setHide(!hide)} aria-label={hide ? "Show balances" : "Hide balances"} aria-pressed={hide} className="size-7 grid place-items-center rounded-sm hover:bg-white/10 hover:text-hero-ink">{hide ? <EyeOff size={16} /> : <Eye size={16} />}</button>
              </div>
              <div className={cx("text-[48px]/[56px] font-semibold tracking-[-0.035em] mt-2 transition-[filter] duration-200 max-sm:text-[38px]/[44px]", hide && "balance-hidden")} aria-live="polite">
                {accounts.isLoading ? <Skel className="h-12 w-72 !bg-white/10" /> : <CountMoney value={total} run={run} />}
              </div>
              <div className={cx("flex gap-7 flex-wrap mt-3.5 text-sm text-hero-muted transition-[filter]", hide && "balance-hidden")}>
                <span>In, 30 days <b className="tnum text-hero-ink font-semibold ml-1.5">{pkr(in30)}</b></span>
                <span>Out <b className="tnum text-hero-ink font-semibold ml-1.5">{pkr(out30)}</b></span>
              </div>
              <div className="flex gap-2.5 flex-wrap mt-7">
                <Link to="/send" className="inline-flex items-center gap-2 h-11 px-[18px] rounded-md bg-white text-[#0B1024] [[data-theme=dark]_&]:bg-primary [[data-theme=dark]_&]:text-on-primary font-semibold text-sm active:scale-[.98] transition-transform"><ArrowUpRight size={18} />Send money</Link>
                <Link to="/requests" className="inline-flex items-center gap-2 h-11 px-[18px] rounded-md border border-hero-line bg-white/5 hover:bg-white/10 font-semibold text-sm"><Banknote size={18} />Request cash</Link>
                <Link to="/open" className="inline-flex items-center gap-2 h-11 px-[18px] rounded-md border border-hero-line bg-white/5 hover:bg-white/10 font-semibold text-sm"><Plus size={18} />Open account</Link>
              </div>
            </motion.section>

            <motion.div variants={item}><Card>
              <CardHead title="Money in and out" sub={<span className="flex gap-4"><span className="inline-flex items-center gap-1.5 before:size-1.5 before:rounded-full before:bg-chart-in">In</span><span className="inline-flex items-center gap-1.5 before:size-1.5 before:rounded-full before:bg-chart-out">Out</span></span>}
                right={<Segmented label="Period" value={days} onChange={setDays} options={[{ value: "7", label: "7 days" }, { value: "30", label: "30 days" }]} />} />
              {activity.isLoading ? <Skel className="h-[196px]" /> : <InOutChart rows={rows} days={Number(days)} />}
            </Card></motion.div>
          </div>

          <div className="flex flex-col gap-6 min-w-0">
            <motion.section variants={item} className="flex flex-col gap-3" aria-label="Accounts">
              <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">Accounts</h2><Link to="/accounts" className={btnClass("ghost", "sm")}>All<ChevronRight size={14} /></Link></div>
              {accounts.isLoading ? <><Skel className="h-[150px] rounded-xl" /><Skel className="h-[150px] rounded-xl" /></> :
                live.slice(0, 3).map((a) => <Link key={a.account_id} to={`/accounts/${a.account_id}`} className="rounded-xl"><AccountCard a={a} compact /></Link>)}
            </motion.section>
            {pending.length > 0 && (
              <motion.div variants={item}><Card>
                <CardHead title="Waiting for the bank" />
                {pending.slice(0, 3).map((r) => (
                  <div key={r.request_id} className="flex items-center gap-3.5 py-2.5">
                    <span className="size-10 rounded-full grid place-items-center bg-pending-soft text-pending shrink-0"><Clock3 size={18} /></span>
                    <span className="flex-1 min-w-0"><b className="block text-[15px] font-semibold">{REQ_LABEL[r.request_type]}</b><span className="text-[13px] text-ink-3">{mask(r.account_number)} · {when(r.requested_at)}</span></span>
                    {r.amount && <b className="tnum font-semibold">{pkr(r.amount)}</b>}
                  </div>
                ))}
                <Link to="/requests" className={cx(btnClass("secondary", "sm", true), "mt-2")}>View requests</Link>
              </Card></motion.div>
            )}
          </div>
        </div>
      )}

      <motion.div variants={item} className="mt-6"><Card>
        <CardHead title="Recent activity" right={<Link to="/activity" className={btnClass("ghost", "sm")}>View all<ChevronRight size={14} /></Link>} />
        {activity.isLoading ? <SkeletonRows /> : activity.isError ? <ErrorState error={activity.error} retry={() => activity.refetch()} /> :
          rows.length === 0 ? <Empty title="No activity yet" body="Money you send and receive shows up here." /> :
          groups.map(([d, rs]) => (
            <div key={d}><div className="text-xs font-medium text-ink-3 pt-3.5 pb-1">{d}</div>{rs.map((r) => <TxnRow key={r.entry_id} r={r} fresh={!!r.is_new && r.direction === "C"} onClick={() => setOpen(r)} />)}</div>
          ))}
      </Card></motion.div>
      <TxnDialog row={open} onClose={() => setOpen(null)} />
    </motion.div>
  );
}

export function groupByDay(rows: ActivityRow[]) {
  const out: [string, ActivityRow[]][] = [];
  for (const r of rows) {
    const d = dayLabel(r.posted_at);
    const g = out.find((x) => x[0] === d);
    if (g) g[1].push(r); else out.push([d, [r]]);
  }
  return out;
}
