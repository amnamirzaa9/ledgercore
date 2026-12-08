export const BANK_SHORT: Record<string, string> = { "Habib Bank Limited": "HBL", "Muslim Commercial Bank": "MCB", "MCB Bank Limited": "MCB", "United Bank Limited": "UBL" };
export const bankCode = (name: string) => BANK_SHORT[name] ?? name.split(" ").map((w) => w[0]).join("").slice(0, 3).toUpperCase();
export const title = (s: string) => (s ? s.charAt(0) + s.slice(1).toLowerCase().replace(/_/g, " ") : "");

const dayFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });
const timeFmt = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });
const fullFmt = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" });

export const parseTs = (iso: string) => new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
export const time = (iso: string) => timeFmt.format(parseTs(iso));
export const fullDate = (iso: string) => fullFmt.format(parseTs(iso));
export function dayLabel(iso: string, today = new Date()) {
  const d = parseTs(iso);
  const t0 = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const diff = Math.round((t0.getTime() - new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) / 86400000);
  return diff === 0 ? "Today" : diff === 1 ? "Yesterday" : dayFmt.format(d);
}
export const when = (iso: string) => `${dayLabel(iso)}, ${time(iso)}`;
export const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export const TXN_LABEL: Record<string, string> = {
  DEPOSIT: "Deposit", WITHDRAWAL: "Withdrawal", INTRA_TRANSFER: "Same-bank transfer", INTER_TRANSFER: "Inter-bank transfer",
  SETTLEMENT: "Settlement", REVERSAL: "Reversal",
};
export const REQ_LABEL: Record<string, string> = {
  DEPOSIT: "Deposit request", WITHDRAWAL: "Withdrawal request", CLOSE_ACCOUNT: "Close account", UNFREEZE_ACCOUNT: "Unfreeze account",
};
