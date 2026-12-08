// Money helpers. Amounts travel as decimal strings ("1500.00"); Number() is for display only.
const fmt = new Intl.NumberFormat("en-PK", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const pkr = (amount: string | number, sign?: "in" | "out") =>
  `${sign === "in" ? "+" : sign === "out" ? "−" : ""}PKR ${fmt.format(Number(amount))}`;
export const mask = (no: string) => `•••• ${no.slice(-4)}`;
export const group4 = (no: string) => no.replace(/\D/g, "").replace(/(\d{4})(?=\d)/g, "$1 ");
/** "1,500" | "1500.5" -> "1500.50"; null if invalid, <= 0, or more than 2 decimals. */
export const parseAmount = (raw: string) => {
  const s = raw.replace(/,/g, "").trim();
  if (!/^\d{1,13}(\.\d{1,2})?$/.test(s) || Number(s) <= 0) return null;
  const [i, d = ""] = s.split(".");
  return `${i}.${d.padEnd(2, "0")}`;
};

/** Parse a "123.45" decimal string into whole paisa (bigint). No floating point. */
export const paisa = (x: string | null | undefined) => {
  const m = /^(-?)(\d*)(?:\.(\d{0,2}))?/.exec(String(x ?? "0").trim().replace(/,/g, "")) ?? ["", "", "0", ""];
  const v = BigInt(m[2] || "0") * 100n + BigInt((m[3] ?? "").padEnd(2, "0") || "0");
  return m[1] ? -v : v;
};
/** Sum decimal strings exactly (integer paisa), returns a "0.00" string. */
export const sum = (xs: (string | null | undefined)[]) => {
  const p = xs.reduce((a, x) => a + paisa(x), 0n);
  const neg = p < 0n, v = neg ? -p : p;
  return `${neg ? "-" : ""}${v / 100n}.${String(v % 100n).padStart(2, "0")}`;
};
export const groupInput = (raw: string) => {
  const s = raw.replace(/[^\d.]/g, "");
  const [i, ...rest] = s.split(".");
  const intPart = (i || "").replace(/^0+(?=\d)/, "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return rest.length ? `${intPart}.${rest.join("").slice(0, 2)}` : intPart;
};
