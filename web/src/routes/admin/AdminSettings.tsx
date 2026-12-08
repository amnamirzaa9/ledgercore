import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { pkr } from "../../lib/money";
import { title } from "../../lib/format";
import { toggleTheme } from "../../lib/theme";
import { useThemeName } from "../../lib/useTheme";
import { useAuth } from "../../components/shell";
import { BankChip, Card, CardHead, ErrorState, KV, PageHead, Segmented, SkeletonRows, cx } from "../../components/ui";
import { Table, td } from "./common";

type S = { banks: { bank_id: number; bank_code: string; bank_name: string; customer_accounts: number; customer_balance: string; cash_balance: string; clearing_balance: string }[]; types: { account_type_id: number; type_name: string; daily_limit: string }[]; database: string; host: string; time_zone: string };

export default function AdminSettings() {
  const { user } = useAuth();
  const theme = useThemeName();
  const q = useQuery({ queryKey: ["admin", "settings"], queryFn: () => api.get<S>("/admin/settings") });
  return (
    <>
      <PageHead title="Settings" sub="Your profile, the connected database and reference data. Read-only." />
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] gap-6 max-[1100px]:grid-cols-1">
        <div className="flex flex-col gap-6">
          <Card><CardHead title="Your profile" /><KV k="Name" v={user.full_name} /><KV k="Role" v="Administrator" /></Card>
          <Card><CardHead title="Appearance" /><Segmented label="Theme" value={theme} onChange={(v) => v !== theme && toggleTheme()} options={[{ value: "light", label: "Light" }, { value: "dark", label: "Dark" }]} /></Card>
          <Card><CardHead title="Database connection" />
            {q.data ? <><KV k="Status" v={<span className="text-credit">Connected</span>} /><KV k="Server" v={q.data.host} /><KV k="Database" v={q.data.database} /><KV k="Time zone" v={q.data.time_zone} /><KV k="App login" v="Admin (least privilege)" /></> : <SkeletonRows n={2} />}
            <p className="text-[13px] text-ink-3 mt-3">Credentials stay on the server and are never shown here.</p>
          </Card>
        </div>
        <div className="flex flex-col gap-6">
          <Card><CardHead title="Banks and system accounts" sub="CASH and CLEARING may go negative by design" />
            {q.isError ? <ErrorState error={q.error} /> : (
              <Table head={["Bank", " Accounts", " Customer money", " Cash", " Clearing"]}>
                {(q.data?.banks ?? []).map((b) => <tr key={b.bank_id}><td className={td}><BankChip code={b.bank_code} /> {b.bank_name}</td>{[String(b.customer_accounts), pkr(b.customer_balance), pkr(b.cash_balance), pkr(b.clearing_balance)].map((v, i) => <td key={i} className={cx(td, "text-right tnum")}>{v}</td>)}</tr>)}
              </Table>
            )}
          </Card>
          <Card><CardHead title="Account types" />{(q.data?.types ?? []).map((t) => <KV key={t.account_type_id} k={title(t.type_name)} v={<span className="tnum">{pkr(t.daily_limit)}</span>} />)}</Card>
        </div>
      </div>
    </>
  );
}
