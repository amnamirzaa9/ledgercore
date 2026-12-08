import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Play } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { pkr } from "../../lib/money";
import { title, when } from "../../lib/format";
import { Button, Card, Empty, ErrorState, PageHead, SkeletonRows, StatusDot, cx, useToast } from "../../components/ui";
import { Table, short, td } from "./common";

type S = { schedule_id: number; from_account: string; payer: string | null; to_account: string; payee: string | null; amount: string; frequency: string; next_run_at: string; is_active: number; is_due: number };

export default function Scheduled() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["admin", "scheduled"], queryFn: () => api.get<S[]>("/admin/scheduled") });
  const due = (q.data ?? []).filter((s) => s.is_due).length;
  const run = useMutation({ mutationFn: () => api.post("/admin/scheduled/run"), onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin"] }); toast({ title: "Due payments processed" }); } });
  return (
    <>
      <PageHead title="Scheduled payments" sub="Standing orders that pay automatically. A MySQL event also runs them daily when the event scheduler is on."
        right={<Button disabled={!due} loading={run.isPending} onClick={() => run.mutate()} title={due ? undefined : "Nothing is due"}><Play size={18} />Pay due now{due ? ` (${due})` : ""}</Button>} />
      {run.isError && <p role="alert" className="text-sm text-debit mb-4">{(run.error as ApiError).message}</p>}
      <Card>
        {q.isLoading ? <SkeletonRows /> : q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : !q.data!.length ? <Empty icon={<CalendarClock size={22} />} title="No scheduled payments" /> : (
          <Table head={["#", "Payer", "From", "Payee", " Amount", "Frequency", "Next run", ""]}>
            {q.data!.map((s) => (
              <tr key={s.schedule_id}><td className={cx(td, "mono text-xs text-ink-3")}>{s.schedule_id}</td><td className={td}>{short(s.payer)}</td><td className={cx(td, "mono text-[13px]")}>•••• {s.from_account.slice(-4)}</td>
                <td className={td}>{short(s.payee) || `•••• ${s.to_account.slice(-4)}`}</td><td className={cx(td, "text-right tnum")}>{pkr(s.amount)}</td><td className={td}>{title(s.frequency)}</td>
                <td className={cx(td, "text-ink-2")}>{when(s.next_run_at)}</td><td className={td}>{!s.is_active ? <StatusDot status="CANCELLED" label="Paused" /> : s.is_due ? <StatusDot status="PENDING" label="Due" /> : null}</td></tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}
