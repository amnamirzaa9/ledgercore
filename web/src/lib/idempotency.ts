import { useRef } from "react";

/** One key per form submit: reused on retry, renewed only after success. */
export function useIdempotencyKey() {
  const ref = useRef(`ui-${crypto.randomUUID()}`);
  return {
    get key() { return ref.current; },
    reset() { ref.current = `ui-${crypto.randomUUID()}`; },
  };
}
