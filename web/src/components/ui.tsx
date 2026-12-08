import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type MouseEvent as RMouseEvent, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, Check, CloudOff, Info, X } from "lucide-react";
import { ease, spring } from "../lib/motion";
import { groupInput } from "../lib/money";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

/* ------------------------------------------------------------------ Button */
type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  kind?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
  full?: boolean;
};
export const btnClass = (kind: BtnProps["kind"] = "primary", size: BtnProps["size"] = "md", full?: boolean) =>
  cx(
    "inline-flex items-center justify-center gap-2 font-semibold whitespace-nowrap select-none transition-[background-color,box-shadow,transform,opacity] duration-150 active:scale-[.98] disabled:opacity-45 disabled:pointer-events-none border",
    size === "sm" && "h-9 px-3.5 rounded-sm text-[13px]",
    size === "md" && "h-11 px-[18px] rounded-md text-sm",
    size === "lg" && "h-[52px] px-6 rounded-md text-[15px]",
    kind === "primary" && "bg-primary text-on-primary border-transparent hover:bg-primary-hover hover:shadow-primary-glow",
    kind === "secondary" && "bg-surface text-ink border-line hover:bg-surface-2",
    kind === "ghost" && "bg-transparent text-primary border-transparent hover:bg-primary-soft px-2.5",
    kind === "danger" && "bg-debit text-white [[data-theme=dark]_&]:text-[#06070D] border-transparent hover:opacity-90",
    full && "w-full",
  );
export function Button({ kind, size, loading, full, className, children, disabled, onClick, ...rest }: BtnProps) {
  // A double-click delivers two clicks before React re-renders the button as
  // disabled/loading. The browser numbers them (event.detail 1, 2, ...), so
  // ignore every click after the first in a burst: writes fire once.
  const guarded = (e: RMouseEvent<HTMLButtonElement>) => {
    if (e.detail > 1) { e.preventDefault(); return; }
    onClick?.(e);
  };
  return (
    <button {...rest} onClick={guarded} disabled={disabled || loading} aria-busy={loading || undefined} className={cx(btnClass(kind, size, full), className)}>
      {loading && <span className="spinner" aria-hidden="true" />}
      {children}
    </button>
  );
}

/* -------------------------------------------------------------------- Card */
export function Card({ className, children, as: As = "section", ...rest }: { className?: string; children: ReactNode; as?: "section" | "div" | "aside" } & Record<string, unknown>) {
  return (
    <As {...rest} className={cx("bg-surface border border-line rounded-lg shadow-card p-6 max-sm:p-5 transition-colors duration-300", className)}>
      {children}
    </As>
  );
}
export function CardHead({ title, sub, right }: { title: ReactNode; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 mb-4 flex-wrap">
      <div className="min-w-0">
        <h2 className="text-lg/6 font-semibold tracking-[-0.01em]">{title}</h2>
        {sub && <p className="text-sm text-ink-2 mt-1">{sub}</p>}
      </div>
      {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  );
}
export function PageHead({ title, sub, right }: { title: ReactNode; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex items-end justify-between gap-4 flex-wrap mt-2 mb-6">
      <div>
        <h1 className="text-[26px]/8 font-semibold tracking-[-0.02em]">{title}</h1>
        {sub && <p className="text-sm text-ink-2 mt-1">{sub}</p>}
      </div>
      {right && <div className="flex items-center gap-2 flex-wrap">{right}</div>}
    </div>
  );
}

/* ------------------------------------------------------------- StatusDot */
const DOT: Record<string, [string, string]> = {
  PENDING: ["text-pending", "Pending"], FROZEN: ["text-frozen", "Frozen"], REJECTED: ["text-debit", "Rejected"],
  FAILED: ["text-debit", "Failed, refunded"], REVERSED: ["text-debit", "Reversed"], CANCELLED: ["text-ink-3", "Cancelled"],
  CLOSED: ["text-ink-3", "Closed"], UNBALANCED: ["text-debit", "Problem found"], WAITING: ["text-pending", "On its way"],
};
/** Only exceptions are labelled. ACTIVE / POSTED / SETTLED / APPROVED show nothing. */
export function StatusDot({ status, label, className }: { status: string; label?: string; className?: string }) {
  const d = DOT[status];
  if (!d && !label) return null;
  return (
    <span className={cx("inline-flex items-center gap-1.5 text-[13px] font-medium before:size-1.5 before:rounded-full before:bg-current", d?.[0] ?? "text-ink-3", className)}>
      {label ?? d?.[1]}
    </span>
  );
}

/* ----------------------------------------------------------------- Fields */
export function Field({ label, hint, error, children, htmlFor, className }: { label: ReactNode; hint?: ReactNode; error?: ReactNode; children: ReactNode; htmlFor?: string; className?: string }) {
  return (
    <div className={className}>
      <label htmlFor={htmlFor} className="block text-[13px]/[18px] font-medium text-ink-2 mb-2">{label}</label>
      {children}
      {(error || hint) && (
        <p role={error ? "alert" : undefined} className={cx("text-xs/4 font-medium mt-2", error ? "text-debit" : "text-ink-3")}>{error || hint}</p>
      )}
    </div>
  );
}
export const inputBox = (error?: unknown) =>
  cx(
    "flex items-center gap-2.5 min-h-12 px-4 rounded-md border bg-surface transition-[border-color,box-shadow,background-color] duration-150",
    "focus-within:border-primary focus-within:shadow-[0_0_0_4px_var(--primary-soft)]",
    error ? "border-debit bg-debit-soft" : "border-control-border",
  );
export const inputEl = "flex-1 min-w-0 bg-transparent outline-none border-0 h-[46px] text-[15px] placeholder:text-ink-3 focus-visible:outline-none";

export function TextInput({ id, icon, error, right, ...rest }: React.InputHTMLAttributes<HTMLInputElement> & { icon?: ReactNode; error?: unknown; right?: ReactNode }) {
  return (
    <div className={inputBox(error)}>
      {icon && <span className="text-ink-3 shrink-0" aria-hidden="true">{icon}</span>}
      <input id={id} aria-invalid={error ? true : undefined} {...rest} className={inputEl} />
      {right}
    </div>
  );
}

export function AmountField({ id, value, onChange, error, hint, label = "Amount", quick = ["1,000", "5,000", "10,000"], onMax }: {
  id: string; value: string; onChange: (v: string) => void; error?: string | null; hint?: ReactNode; label?: string; quick?: string[]; onMax?: () => void;
}) {
  return (
    <Field label={label} htmlFor={id} error={error} hint={hint}>
      <div className={cx("flex items-baseline gap-3 px-[18px] py-3.5 rounded-[16px] border bg-surface transition-[border-color,box-shadow] duration-150 focus-within:border-primary focus-within:shadow-[0_0_0_4px_var(--primary-soft)]",
        error ? "border-debit bg-debit-soft" : "border-control-border")}>
        <span className="text-lg font-medium text-ink-3">PKR</span>
        <input id={id} inputMode="decimal" autoComplete="off" placeholder="0" value={value} aria-invalid={error ? true : undefined}
          onChange={(e) => onChange(groupInput(e.target.value))}
          className="tnum w-full min-w-0 bg-transparent border-0 outline-none text-[40px]/[48px] font-medium tracking-[-0.03em] placeholder:text-ink-3/60 focus-visible:outline-none max-sm:text-[34px]" />
      </div>
      <div className="flex gap-2 flex-wrap mt-3">
        {quick.map((q) => (
          <button key={q} type="button" onClick={() => onChange(q)} className="h-8 px-3 rounded-full border border-line bg-surface text-[13px] font-medium text-ink-2 hover:border-primary hover:text-primary transition-colors">{q}</button>
        ))}
        {onMax && <button type="button" onClick={onMax} className="h-8 px-3 rounded-full border border-line bg-surface text-[13px] font-medium text-ink-2 hover:border-primary hover:text-primary transition-colors">Max</button>}
      </div>
    </Field>
  );
}

/* -------------------------------------------------------------- Segmented */
export function Segmented<T extends string>({ options, value, onChange, label, className, full }: {
  options: { value: T; label: ReactNode }[]; value: T; onChange: (v: T) => void; label: string; className?: string; full?: boolean;
}) {
  const id = useId();
  return (
    <div role="group" aria-label={label} className={cx("inline-flex bg-surface-2 rounded-md p-1 gap-0.5", full && "flex w-full", className)}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={o.value} type="button" aria-pressed={on} onClick={() => onChange(o.value)}
            className={cx("relative h-9 px-4 rounded-[10px] text-sm font-medium transition-colors", full && "flex-1", on ? "text-ink" : "text-ink-2 hover:text-ink")}>
            {on && <motion.span layoutId={`seg-${id}`} transition={spring.snappy} className="absolute inset-0 rounded-[10px] bg-surface shadow-card [[data-theme=dark]_&]:bg-surface-3" />}
            <span className="relative">{o.label}</span>
          </button>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------- Dialog & Sheet */
export function Dialog({ open, onClose, children, label, wide, side }: { open: boolean; onClose: () => void; children: ReactNode; label: string; wide?: boolean; side?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const back = useRef<Element | null>(null);
  // Keep the latest onClose in a ref: callers pass inline arrows, and the
  // effect below must run only when the dialog opens/closes. Otherwise every
  // parent re-render (a background refetch) would move focus out and back.
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    if (!open) return;
    back.current = document.activeElement;
    const t = setTimeout(() => {
      const f = box.current?.querySelector<HTMLElement>("[data-autofocus], input, textarea, select, button:not([data-close])");
      (f ?? box.current)?.focus();
    }, 30);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeRef.current();
      if (e.key === "Tab" && box.current) {
        const els = box.current.querySelectorAll<HTMLElement>("a[href], button:not([disabled]), input, textarea, select, [tabindex]:not([tabindex='-1'])");
        if (!els.length) return;
        const firstEl = els[0], lastEl = els[els.length - 1];
        if (e.shiftKey && document.activeElement === firstEl) { e.preventDefault(); lastEl.focus(); }
        else if (!e.shiftKey && document.activeElement === lastEl) { e.preventDefault(); firstEl.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => { clearTimeout(t); document.removeEventListener("keydown", onKey); document.body.style.overflow = ""; (back.current as HTMLElement | null)?.focus?.(); };
  }, [open]);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className={cx("fixed inset-0 z-50 flex p-4 max-sm:p-0", side ? "justify-end items-stretch" : "items-center justify-center max-sm:items-end")}
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.16 } }}>
          <div className="absolute inset-0 bg-overlay" onClick={onClose} aria-hidden="true" />
          <motion.div ref={box} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1}
            initial={side ? { x: 40, opacity: 0 } : { opacity: 0, y: 24, scale: 0.96 }}
            animate={side ? { x: 0, opacity: 1, transition: { duration: 0.42, ease: ease.out } } : { opacity: 1, y: 0, scale: 1, transition: spring.soft }}
            exit={side ? { x: 40, opacity: 0, transition: { duration: 0.2 } } : { opacity: 0, y: 12, scale: 0.98, transition: { duration: 0.16, ease: ease.in } }}
            className={cx("relative bg-surface shadow-overlay outline-none overflow-y-auto",
              side ? "w-[min(480px,100%)] rounded-xl p-7 max-sm:rounded-none max-sm:w-full" : cx("w-full rounded-xl p-7 max-h-[92vh] max-sm:rounded-b-none max-sm:p-5 max-sm:pb-8", wide ? "max-w-[520px]" : "max-w-[420px]"))}>
            <span className="hidden max-sm:block mx-auto -mt-1 mb-4 w-10 h-[5px] rounded bg-surface-3" aria-hidden="true" />
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
export function CloseButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" data-close onClick={onClick} aria-label="Close" className="size-9 grid place-items-center rounded-[10px] text-ink-2 hover:bg-surface-2 hover:text-ink">
      <X size={18} />
    </button>
  );
}
export function ConfirmDialog({ open, onClose, title, body, confirm, danger, onConfirm, loading, icon, disabled, children }: {
  open: boolean; onClose: () => void; title: string; body?: ReactNode; confirm: string; danger?: boolean; onConfirm: () => void; loading?: boolean; icon?: ReactNode; disabled?: boolean; children?: ReactNode;
}) {
  return (
    <Dialog open={open} onClose={onClose} label={title}>
      {icon && <div className={cx("size-12 rounded-full grid place-items-center mb-4", danger ? "bg-debit-soft text-debit" : "bg-primary-soft text-primary")}>{icon}</div>}
      <h2 className="text-lg/6 font-semibold">{title}</h2>
      {body && <div className="text-[15px]/[22px] text-ink-2 mt-2">{body}</div>}
      {children}
      <div className="flex gap-2.5 mt-6">
        <Button kind="secondary" full onClick={onClose}>Cancel</Button>
        <Button kind={danger ? "danger" : "primary"} full onClick={onConfirm} loading={loading} disabled={disabled}>{confirm}</Button>
      </div>
    </Dialog>
  );
}

/* --------------------------------------------------------------- Toasts */
type ToastT = { id: number; title: string; sub?: string; tone?: "ok" | "bad" };
const ToastCtx = createContext<(t: Omit<ToastT, "id">) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastT[]>([]);
  const push = useCallback((t: Omit<ToastT, "id">) => {
    const id = Date.now() + Math.random();
    setItems((xs) => [...xs.filter((x) => x.title !== t.title).slice(-2), { ...t, id }]);
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 4000);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed top-5 right-5 z-[60] flex flex-col gap-2.5 w-[340px] max-sm:left-4 max-sm:right-4 max-sm:w-auto" aria-live="polite" role="status">
        <AnimatePresence initial={false}>
          {items.map((t) => (
            <motion.div key={t.id} layout initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0, transition: { duration: 0.24, ease: ease.out } }}
              exit={{ opacity: 0, transition: { duration: 0.16 } }}
              className="relative overflow-hidden flex gap-3 items-start px-4 py-3.5 rounded-md bg-ink text-bg shadow-overlay">
              <span className={cx("size-5 rounded-full grid place-items-center shrink-0 mt-px", t.tone === "bad" ? "bg-debit" : "bg-credit")} aria-hidden="true">
                {t.tone === "bad" ? <AlertTriangle size={11} strokeWidth={3} className="text-bg" /> : <Check size={12} strokeWidth={3} className="text-bg" />}
              </span>
              <div className="min-w-0"><b className="block text-sm font-semibold">{t.title}</b>{t.sub && <span className="text-[13px] opacity-75">{t.sub}</span>}</div>
              <motion.i className="absolute left-0 bottom-0 h-0.5 bg-[#6E7DFF]" initial={{ width: "100%" }} animate={{ width: 0, transition: { duration: 4, ease: "linear" } }} />
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  );
}

/* --------------------------------------------------- Skeleton / Empty / Error */
export const Skel = ({ className }: { className?: string }) => <div className={cx("skel", className)} aria-hidden="true" />;
export function SkeletonRows({ n = 4 }: { n?: number }) {
  return (
    <div className="flex flex-col gap-4 py-2" aria-label="Loading" role="status">
      {Array.from({ length: n }).map((_, i) => (
        <div key={i} className="flex items-center gap-3"><Skel className="size-10 rounded-full" /><div className="flex-1 flex flex-col gap-2"><Skel className="h-3 w-3/5" /><Skel className="h-2.5 w-1/3" /></div><Skel className="h-3 w-20" /></div>
      ))}
    </div>
  );
}
export function Empty({ icon, title, body, action }: { icon?: ReactNode; title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center text-center gap-2.5 py-12 px-4">
      {icon && <span className="size-[52px] rounded-full grid place-items-center bg-surface-2 text-ink-2 mb-1">{icon}</span>}
      <b className="text-base">{title}</b>
      {body && <span className="text-sm text-ink-3 max-w-[300px]">{body}</span>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const e = error as { message?: string; ref?: string; code?: string };
  return (
    <Empty icon={e?.code === "offline" ? <CloudOff size={22} /> : <Info size={22} />} title={e?.code === "forbidden" ? "You don't have access to this" : "Couldn't load this"}
      body={<>{e?.message ?? "Something went wrong."}{e?.ref && <span className="block mono text-xs mt-1">{e.ref}</span>}</>}
      action={retry && <Button kind="secondary" onClick={retry}>Try again</Button>} />
  );
}

/* --------------------------------------------------------------- Brand */
export function Mark({ size = 28, variant = "auto" }: { size?: number; variant?: "auto" | "light" | "white" }) {
  const image = (src: string, className?: string) => (
    <img src={src} width={size} height={size} className={cx("shrink-0 object-contain", className)} alt="" aria-hidden="true" />
  );
  if (variant === "light") return image("/logo-light.png");
  if (variant === "white") return image("/logo-white.png");
  return (
    <span className="inline-flex shrink-0" aria-hidden="true">
      {image("/logo-dark.png", "dark:hidden")}
      {image("/logo-light.png", "hidden dark:block")}
    </span>
  );
}
export const BankChip = ({ code, onInk }: { code: string; onInk?: boolean }) => (
  <span className={cx("mono text-[11px] font-semibold px-[7px] py-0.5 rounded-[6px]", onInk ? "bg-white/10 text-hero-ink" : "bg-surface-2 text-ink-2")}>{code}</span>
);
export function KV({ k, v, mono }: { k: ReactNode; v: ReactNode; mono?: boolean }) {
  return (
    <div className="flex justify-between gap-4 py-2.5 text-sm text-ink-2 border-b border-line last:border-0">
      <span>{k}</span><b className={cx("font-medium text-ink text-right", mono && "mono")}>{v}</b>
    </div>
  );
}
export function Banner({ tone, icon, children, action }: { tone: "pending" | "debit" | "credit" | "frozen" | "info"; icon?: ReactNode; children: ReactNode; action?: ReactNode }) {
  const cls = { pending: "bg-pending-soft text-pending", debit: "bg-debit-soft text-debit", credit: "bg-credit-soft text-credit", frozen: "bg-frozen-soft text-frozen", info: "bg-surface-2 text-ink-2" }[tone];
  return (
    <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className={cx("flex items-center gap-3 px-4 py-3 rounded-[16px] text-sm/5", cls)} role="status">
      {icon && <span className="shrink-0">{icon}</span>}<span className="flex-1 text-ink">{children}</span>{action}
    </motion.div>
  );
}
