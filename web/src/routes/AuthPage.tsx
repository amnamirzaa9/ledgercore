import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, ArrowRight, CheckCircle2, Clock3, CloudOff, Eye, EyeOff, Lock, Mail, Phone, User as UserIcon } from "lucide-react";
import { api, ApiError, type User } from "../lib/api";
import { ease } from "../lib/motion";
import { useMedia } from "../lib/useMedia";
import { BankChip, Banner, Button, Field, Mark, TextInput, cx } from "../components/ui";
import { ThemeButton } from "../components/shell";
import type { SignInNote } from "../App";

type Props = { mode: "in" | "up"; note: SignInNote; onAuthed: (u: User) => void; setNote: (n: SignInNote) => void };

export default function AuthPage({ mode, note, onAuthed, setNote }: Props) {
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const go = (m: "in" | "up") => { setNote(null); nav(m === "in" ? "/signin" : "/register"); };
  const isIn = mode === "in";
  const phone = useMedia("(max-width: 767px)");

  return (
    <div className="min-h-screen grid place-items-center px-6 py-10 max-sm:p-0 bg-[radial-gradient(1200px_600px_at_80%_-10%,var(--primary-soft),transparent_60%)]">
      <ThemeButton className="fixed top-5 right-5 z-20 max-sm:top-4 max-sm:right-4 max-sm:bg-white/10 max-sm:border-white/20 max-sm:text-white" />
      <div className="relative w-[min(1040px,100%)] min-h-[620px] grid grid-cols-2 max-md:grid-cols-1 bg-surface border border-line rounded-xl shadow-overlay overflow-hidden max-sm:rounded-none max-sm:border-0 max-sm:min-h-screen">
        {/* Brand panel: slides across on desktop, becomes a header on phones */}
        <motion.aside className="ink-surface absolute inset-y-0 left-0 w-1/2 z-10 p-12 flex flex-col justify-between max-md:relative max-md:w-full max-md:min-h-[200px] max-md:p-7 max-md:rounded-b-xl"
          initial={false} animate={{ x: isIn && !phone ? "100%" : "0%" }} transition={{ duration: 0.64, ease: ease.inOut }}>
          <div className="flex items-center gap-2.5 font-semibold text-base"><Mark variant="white" />TransacX</div>
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={mode} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0, transition: { delay: 0.3, duration: 0.42, ease: ease.out } }} exit={{ opacity: 0, transition: { duration: 0.15 } }}
              className="flex flex-col gap-[18px]">
              <p className="text-[30px]/9 font-semibold tracking-[-0.025em] max-md:text-[26px]/8">{isIn ? <>Every rupee,<br />accounted for twice.</> : <>One login.<br />Every account.</>}</p>
              <p className="text-[15px]/[22px] text-hero-muted max-w-[340px] max-md:hidden">{isIn ? "Double-entry banking across HBL, MCB and UBL." : "Open savings or current accounts at any partner bank."}</p>
              <div className="max-md:hidden">
                <button type="button" onClick={() => go(isIn ? "up" : "in")} className="inline-flex items-center gap-2 h-11 px-[18px] rounded-md border border-hero-line bg-white/5 hover:bg-white/10 font-semibold text-sm transition-colors">
                  {isIn ? <>Create an account<ArrowRight size={16} /></> : <><ArrowLeft size={16} />I have an account</>}
                </button>
              </div>
            </motion.div>
          </AnimatePresence>
          <div className="flex gap-2 max-md:hidden"><BankChip code="HBL" onInk /><BankChip code="MCB" onInk /><BankChip code="UBL" onInk /></div>
        </motion.aside>

        <section className={cx("px-14 py-12 flex flex-col justify-center max-md:px-5 max-md:py-7", isIn ? "col-start-1" : "col-start-2 max-md:col-start-1")}>
          <div className="hidden max-md:flex mb-5">
            <div role="group" aria-label="Sign in or create account" className="flex w-full bg-surface-2 rounded-md p-1">
              {(["in", "up"] as const).map((m) => (
                <button key={m} type="button" aria-pressed={mode === m} onClick={() => go(m)} className={cx("relative flex-1 h-9 rounded-[10px] text-sm font-medium", mode === m ? "text-ink" : "text-ink-2")}>
                  {mode === m && <motion.span layoutId="auth-tab" className="absolute inset-0 rounded-[10px] bg-surface shadow-card [[data-theme=dark]_&]:bg-surface-3" />}
                  <span className="relative">{m === "in" ? "Sign in" : "Create account"}</span>
                </button>
              ))}
            </div>
          </div>
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={mode} initial={{ opacity: 0, x: isIn ? -28 : 28 }} animate={{ opacity: 1, x: 0, transition: { delay: 0.18, duration: 0.32, ease: ease.out } }}
              exit={{ opacity: 0, x: isIn ? 24 : -24, transition: { duration: 0.2, ease: ease.in } }}>
              {isIn ? <SignIn note={note} email={email} setEmail={setEmail} onAuthed={onAuthed} toUp={() => go("up")} />
                : <SignUp onDone={(e) => { setEmail(e); setNote("created"); nav("/signin"); }} toIn={() => go("in")} />}
            </motion.div>
          </AnimatePresence>
        </section>
      </div>
    </div>
  );
}

function Password({ id, value, onChange, auto, error, placeholder }: { id: string; value: string; onChange: (v: string) => void; auto: string; error?: unknown; placeholder?: string }) {
  const [show, setShow] = useState(false);
  return (
    <TextInput id={id} type={show ? "text" : "password"} value={value} onChange={(e) => onChange(e.target.value)} autoComplete={auto} icon={<Lock size={18} />} error={error} placeholder={placeholder}
      right={<button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"} className="text-ink-3 hover:text-ink size-7 grid place-items-center rounded-sm">{show ? <EyeOff size={18} /> : <Eye size={18} />}</button>} />
  );
}

function SignIn({ note, email, setEmail, onAuthed, toUp }: { note: SignInNote; email: string; setEmail: (v: string) => void; onAuthed: (u: User) => void; toUp: () => void }) {
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null); setBusy(true);
    try { const r = await api.post<{ user: User }>("/auth/login", { email, password }); onAuthed(r.user); }
    catch (x) { setErr(x as ApiError); setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      <div><h1 className="text-[36px]/10 font-semibold tracking-[-0.03em] max-md:text-[28px]/9">Welcome back</h1><p className="text-[15px] text-ink-2 mt-1">Sign in to your accounts.</p></div>
      {note === "expired" && <Banner tone="pending" icon={<Clock3 size={18} />}><b className="font-semibold">Your session ended.</b> Sign in again. Nothing was sent twice.</Banner>}
      {note === "created" && <Banner tone="credit" icon={<CheckCircle2 size={18} />}>Account created. Sign in to continue.</Banner>}
      {note === "offline" && err?.code !== "offline" && <Banner tone="debit" icon={<CloudOff size={18} />}><b className="font-semibold">Can't reach the bank right now.</b> Try signing in again when the service is available.</Banner>}
      {note === "logout_unconfirmed" && <Banner tone="pending" icon={<CloudOff size={18} />}>You are signed out on this device, but the bank could not confirm that the server session ended.</Banner>}
      {err?.code === "offline" && <Banner tone="debit" icon={<CloudOff size={18} />}><b className="font-semibold">Can't reach the bank right now.</b> Try again in a moment.</Banner>}
      <Field label="Email" htmlFor="si-email"><TextInput id="si-email" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} icon={<Mail size={18} />} placeholder="you@example.pk" required /></Field>
      <Field label="Password" htmlFor="si-pass" error={err && err.code !== "offline" ? err.message : null}><Password id="si-pass" value={password} onChange={setPassword} auto="current-password" error={err && err.code !== "offline"} /></Field>
      <Button type="submit" size="lg" full loading={busy} disabled={!email || !password}>{busy ? "Signing in…" : "Sign in"}</Button>
      <p className="text-sm text-ink-2 text-center">New to TransacX? <button type="button" onClick={toUp} className="text-primary font-semibold">Create an account</button></p>
    </form>
  );
}

function SignUp({ onDone, toIn }: { onDone: (email: string) => void; toIn: () => void }) {
  const [f, setF] = useState({ full_name: "", email: "", phone: "", password: "" });
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  const len = f.password.length;
  const strength = [len >= 1, len >= 5, len >= 8, len >= 12 && /[^A-Za-z0-9]/.test(f.password)];
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null); setBusy(true);
    try { await api.post("/auth/register", f); onDone(f.email.trim().toLowerCase()); }
    catch (x) { setErr(x as ApiError); setBusy(false); }
  };
  const m = err?.message ?? "";
  const on = (word: string) => (m.toLowerCase().includes(word) ? m : null);
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <div><h1 className="text-[36px]/10 font-semibold tracking-[-0.03em] max-md:text-[28px]/9">Create your account</h1><p className="text-[15px] text-ink-2 mt-1">It takes a minute. You can open bank accounts right after.</p></div>
      <Field label="Full name" htmlFor="su-name" error={on("name")}><TextInput id="su-name" value={f.full_name} onChange={set("full_name")} autoComplete="name" icon={<UserIcon size={18} />} placeholder="Maya Rafiq" error={on("name")} /></Field>
      <div className="grid grid-cols-2 gap-3 max-sm:grid-cols-1">
        <Field label="Email" htmlFor="su-email" error={on("email")}><TextInput id="su-email" type="email" value={f.email} onChange={set("email")} autoComplete="email" icon={<Mail size={18} />} placeholder="you@example.pk" error={on("email")} /></Field>
        <Field label="Phone (optional)" htmlFor="su-phone"><TextInput id="su-phone" type="tel" value={f.phone} onChange={set("phone")} autoComplete="tel" icon={<Phone size={18} />} placeholder="03xx xxxxxxx" /></Field>
      </div>
      <Field label="Password" htmlFor="su-pass" error={on("password")} hint={len === 0 ? "At least 8 characters." : len < 8 ? `${8 - len} more characters` : "Good. Longer with a symbol is stronger."}>
        <Password id="su-pass" value={f.password} onChange={(v) => setF({ ...f, password: v })} auto="new-password" error={on("password")} placeholder="At least 8 characters" />
        <div className="flex gap-1.5 mt-2.5" aria-hidden="true">{strength.map((s, i) => <i key={i} className={cx("flex-1 h-1 rounded transition-colors duration-200", s ? (len >= 8 ? "bg-credit" : "bg-pending") : "bg-surface-3")} />)}</div>
      </Field>
      {err && !on("name") && !on("email") && !on("password") && <p role="alert" className="text-sm text-debit">{m}</p>}
      <Button type="submit" size="lg" full loading={busy} disabled={!f.full_name || !f.email || len < 8}>{busy ? "Creating account…" : "Create account"}</Button>
      <p className="text-sm text-ink-2 text-center">Already have an account? <button type="button" onClick={toIn} className="text-primary font-semibold">Sign in</button></p>
    </form>
  );
}
