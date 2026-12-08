// Thin client for the LedgerCore API. Cookies carry the session; every write
// sends X-LedgerCore: 1 (the API refuses writes without it).
export class ApiError extends Error {
  status: number;
  code: string;
  ref?: string;
  constructor(status: number, code: string, message: string, ref?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.ref = ref;
  }
}

type Listener = (reason: "session_ended" | "offline") => void;
const listeners = new Set<Listener>();
export const onSessionProblem = (fn: Listener) => {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
};


const API_BASE_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/api${path}`, {
      method,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        "X-LedgerCore": "1",
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    listeners.forEach((l) => l("offline"));
    throw new ApiError(0, "offline", "Can't reach the bank right now. Nothing was changed.");
  }

  const data = res.status === 204 ? null : await res.json().catch(() => null);

  if (!res.ok) {
    const code = data?.code ?? "error";
    if (res.status === 401 && path !== "/me" && path !== "/auth/login") {
      listeners.forEach((l) => l("session_ended"));
    }
    throw new ApiError(res.status, code, data?.message ?? "Something went wrong. Nothing was sent.", data?.ref);
  }

  return data as T;
}


export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b: unknown = {}) => request<T>("POST", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
};

// ------------------------------------------------------------ shapes
export type Money = string; // "1500.00", never a float
export type User = { customer_id: number; full_name: string; role: "CUSTOMER" | "ADMIN" };
export type MyAccount = { account_id: number; account_number: string; bank_name: string; type_name: string; balance: Money; status: "ACTIVE" | "FROZEN" | "CLOSED"; opened_at: string };
export type ActivityRow = { entry_id: number; posted_at: string; my_account_id: number; my_account: string; txn_id: number; txn_type: string; status: string; direction: "C" | "D"; amount: Money; is_new: number; title: string; state: string };
export type MyRequest = { request_id: number; account_id: number; account_number: string; request_type: string; amount: Money | null; status: string; reason: string | null; requested_at: string; reviewed_at: string | null; txn_id: number | null; cancelled_at: string | null };
export type Bank = { bank_id: number; bank_name: string; bank_code: string };
export type AccountType = { account_type_id: number; type_name: string; daily_limit: Money };
export type Found = { account_id: number; account_number: string; bank_id: number; bank_code: string; bank_name: string; holder_name: string };
