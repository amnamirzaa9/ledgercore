import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import { api, onSessionProblem, type User } from "./lib/api";
import { Auth, AppShell } from "./components/shell";
import { Button, Card, Empty, SkeletonRows } from "./components/ui";
import AuthPage from "./routes/AuthPage";

const Home = lazy(() => import("./routes/customer/Home"));
const Accounts = lazy(() => import("./routes/customer/Accounts"));
const OpenAccount = lazy(() => import("./routes/customer/OpenAccount"));
const Send = lazy(() => import("./routes/customer/Send"));
const Activity = lazy(() => import("./routes/customer/Activity"));
const Requests = lazy(() => import("./routes/customer/Requests"));
const AdminOverview = lazy(() => import("./routes/admin/Overview"));
const Approvals = lazy(() => import("./routes/admin/Approvals"));
const CashDesk = lazy(() => import("./routes/admin/CashDesk"));
const Settlement = lazy(() => import("./routes/admin/Settlement"));
const Recon = lazy(() => import("./routes/admin/Recon"));
const Transactions = lazy(() => import("./routes/admin/Transactions"));
const Customers = lazy(() => import("./routes/admin/Customers"));
const AdminAccounts = lazy(() => import("./routes/admin/AdminAccounts"));
const Scheduled = lazy(() => import("./routes/admin/Scheduled"));
const Reports = lazy(() => import("./routes/admin/Reports"));
const AdminActivity = lazy(() => import("./routes/admin/AdminActivity"));
const AdminSettings = lazy(() => import("./routes/admin/AdminSettings"));

export type SignInNote = "expired" | "offline" | "created" | null;

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [note, setNote] = useState<SignInNote>(null);
  const qc = useQueryClient();
  const nav = useNavigate();
  const loc = useLocation();

  useEffect(() => {
    api.get<{ user: User | null }>("/session").then((r) => setUser(r.user)).catch(() => setUser(null));
  }, []);

  useEffect(() => onSessionProblem((why) => {
    if (why === "session_ended") { qc.clear(); setUser(null); setNote("expired"); nav("/signin", { replace: true }); }
  }), [qc, nav]);

  const signOut = useCallback(async () => {
    try { await api.post("/auth/logout"); } catch { /* already gone */ }
    qc.clear(); setUser(null); setNote(null); nav("/signin", { replace: true });
  }, [qc, nav]);

  if (user === undefined) return <div className="min-h-screen grid place-items-center"><span className="spinner text-primary" aria-label="Loading" /></div>;

  if (!user) {
    return (
      <Routes>
        <Route path="/signin" element={<AuthPage mode="in" note={note} onAuthed={(u) => { setUser(u); setNote(null); nav(u.role === "ADMIN" ? "/admin" : "/", { replace: true }); }} setNote={setNote} />} />
        <Route path="/register" element={<AuthPage mode="up" note={note} onAuthed={(u) => { setUser(u); nav("/", { replace: true }); }} setNote={setNote} />} />
        <Route path="*" element={<Navigate to="/signin" replace state={{ from: loc.pathname }} />} />
      </Routes>
    );
  }

  const admin = user.role === "ADMIN";
  return (
    <Auth.Provider value={{ user, signOut }}>
      <AppShell>
        <Suspense fallback={<div className="pt-6"><SkeletonRows n={5} /></div>}>
          <Routes>
            {admin ? (
              <>
                <Route path="/admin" element={<AdminOverview />} />
                <Route path="/admin/approvals" element={<Approvals />} />
                <Route path="/admin/cash" element={<CashDesk />} />
                <Route path="/admin/settlement" element={<Settlement />} />
                <Route path="/admin/reconciliation" element={<Recon />} />
                <Route path="/admin/transactions" element={<Transactions />} />
                <Route path="/admin/customers" element={<Customers />} />
                <Route path="/admin/customers/:id" element={<Customers />} />
                <Route path="/admin/accounts" element={<AdminAccounts />} />
                <Route path="/admin/accounts/:id" element={<AdminAccounts />} />
                <Route path="/admin/scheduled" element={<Scheduled />} />
                <Route path="/admin/reports" element={<Reports />} />
                <Route path="/admin/activity" element={<AdminActivity />} />
                <Route path="/admin/settings" element={<AdminSettings />} />
                <Route path="/" element={<Navigate to="/admin" replace />} />
                <Route path="/signin" element={<Navigate to="/admin" replace />} />
                <Route path="*" element={<NoAccess admin />} />
              </>
            ) : (
              <>
                <Route path="/" element={<Home />} />
                <Route path="/accounts" element={<Accounts />} />
                <Route path="/accounts/:id" element={<Accounts />} />
                <Route path="/open" element={<OpenAccount />} />
                <Route path="/send" element={<Send />} />
                <Route path="/activity" element={<Activity />} />
                <Route path="/requests" element={<Requests />} />
                <Route path="/signin" element={<Navigate to="/" replace />} />
                <Route path="/register" element={<Navigate to="/" replace />} />
                <Route path="*" element={<NoAccess />} />
              </>
            )}
          </Routes>
        </Suspense>
      </AppShell>
    </Auth.Provider>
  );
}

function NoAccess({ admin }: { admin?: boolean }) {
  const loc = useLocation();
  const nav = useNavigate();
  const staffPage = loc.pathname.startsWith("/admin");
  return (
    <Card className="max-w-[560px] mx-auto mt-10">
      <Empty icon={<Lock size={22} />}
        title={staffPage && !admin ? "This page is for bank staff" : "Page not found"}
        body={staffPage && !admin ? "Your login can't open it, and the bank's database would refuse it anyway." : "The link may be old."}
        action={<Button kind="secondary" onClick={() => nav(admin ? "/admin" : "/")}>Back to {admin ? "Overview" : "Home"}</Button>} />
    </Card>
  );
}
