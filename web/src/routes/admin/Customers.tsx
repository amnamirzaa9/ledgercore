import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { api } from "../../lib/api";
import { group4, pkr } from "../../lib/money";
import { REQ_LABEL, fullDate, title, when } from "../../lib/format";
import { BankChip, Card, CardHead, Empty, ErrorState, KV, PageHead, SkeletonRows, StatusDot, cx } from "../../components/ui";
import { SearchBox, Table, rowBtn, rowKeys, td, type Req } from "./common";

type C = { customer_id: number; full_name: string; email: string; phone: string | null; created_at: string; accounts: number; frozen_accounts: number; total_balance: string; pending_requests: number };
type A = { account_id: number; account_number: string; bank_code: string; type_name: string; balance: string; status: string };

export default function Customers() {
  const { id } = useParams();
  return id ? <Profile id={Number(id)} /> : <List />;
}

function List() {
  const nav = useNavigate();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => { const t = setTimeout(() => setQ(text), 300); return () => clearTimeout(t); }, [text]);
  const list = useQuery({ queryKey: ["admin", "customers", q], placeholderData: keepPreviousData, queryFn: () => api.get<C[]>(`/admin/customers?q=${encodeURIComponent(q)}`) });
  return (
    <>
      <PageHead title="Customers" sub="Everyone registered with LedgerCore." />
      <Card className="mb-6 p-4"><SearchBox label="Search customers" value={text} onChange={setText} placeholder="Search by name, email or phone" /></Card>
      <Card>
        {list.isLoading ? <SkeletonRows /> : list.isError ? <ErrorState error={list.error} retry={() => list.refetch()} /> : !list.data!.length ? <Empty icon={<Search size={22} />} title="No customers found" body="Try a different search." /> : (
          <Table head={["Customer", "Accounts", " Total balance", "", "Joined", ""]}>
            {list.data!.map((c) => (
              <tr key={c.customer_id} className={rowBtn} {...rowKeys(() => nav(`/admin/customers/${c.customer_id}`))}>
                <td className={cx(td, "max-w-[340px] truncate")}><b className="font-medium">{c.full_name}</b><div className="text-[13px] text-ink-3 truncate">{c.email}</div></td>
                <td className={td}>{c.accounts}{c.frozen_accounts > 0 && <StatusDot className="ml-2" status="FROZEN" label={`${c.frozen_accounts} frozen`} />}</td>
                <td className={cx(td, "text-right tnum")}>{pkr(c.total_balance)}</td>
                <td className={td}>{c.pending_requests > 0 && <StatusDot status="PENDING" label={`${c.pending_requests} pending`} />}</td>
                <td className={cx(td, "text-ink-2")}>{fullDate(c.created_at)}</td><td className={td}><ChevronRight size={16} className="text-ink-3" /></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}

function Profile({ id }: { id: number }) {
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["admin", "customer", id], queryFn: () => api.get<{ customer: C & { role: string }; accounts: A[]; requests: Req[] }>(`/admin/customers/${id}`) });
  if (q.isLoading) return <Card className="mt-6"><SkeletonRows /></Card>;
  if (q.isError) return <Card className="mt-6"><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  const { customer: c, accounts, requests } = q.data!;
  return (
    <>
      <Link to="/admin/customers" className="inline-flex items-center gap-1.5 text-sm font-medium text-primary mt-2 mb-4"><ChevronLeft size={16} />Customers</Link>
      <div className="flex items-center gap-4 mb-6">
        <span className="size-14 rounded-full grid place-items-center text-base font-semibold bg-surface-2 text-ink-2" aria-hidden="true">{c.full_name.split(" ").map((w) => w[0]).slice(0, 2).join("")}</span>
        <div className="min-w-0"><h1 className="text-[26px]/8 font-semibold tracking-[-0.02em] break-words">{c.full_name}</h1><p className="text-sm text-ink-2">Customer #{c.customer_id} · joined {fullDate(c.created_at)}</p></div>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-6 max-[1100px]:grid-cols-1">
        <Card><CardHead title="Profile" sub="Read-only" /><KV k="Email" v={<span className="break-all">{c.email}</span>} /><KV k="Phone" v={c.phone ?? "—"} /><KV k="Accounts" v={accounts.length} /></Card>
        <div className="flex flex-col gap-6">
          <Card><CardHead title="Accounts" />
            {!accounts.length ? <p className="text-sm text-ink-3">No accounts yet.</p> : (
              <Table head={["Account", "Bank", "Type", "", " Balance"]}>
                {accounts.map((a) => (
                  <tr key={a.account_id} className={rowBtn} {...rowKeys(() => nav(`/admin/accounts/${a.account_id}`))}>
                    <td className={cx(td, "mono")}>{group4(a.account_number)}</td><td className={td}><BankChip code={a.bank_code} /></td><td className={td}>{title(a.type_name)}</td>
                    <td className={td}><StatusDot status={a.status} /></td><td className={cx(td, "text-right tnum")}>{pkr(a.balance)}</td>
                  </tr>
                ))}
              </Table>
            )}
          </Card>
          <Card><CardHead title="Recent requests" />
            {!requests.length ? <p className="text-sm text-ink-3">No requests.</p> : requests.map((r) => (
              <KV key={r.request_id} k={`${REQ_LABEL[r.request_type]} · ${when(r.requested_at)}`} v={<span className="inline-flex items-center gap-3">{r.amount && <span className="tnum">{pkr(r.amount)}</span>}{r.status === "APPROVED" ? "Approved" : <StatusDot status={r.status} />}</span>} />
            ))}
          </Card>
        </div>
      </div>
    </>
  );
}
