// Theme: <html data-theme="light|dark">, circular reveal via View Transitions API.
export type Theme = "light" | "dark";
export const initialTheme = (): Theme =>
  (localStorage.getItem("theme") as Theme) ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

export function setTheme(next: Theme) {
  document.documentElement.dataset.theme = next;
  localStorage.setItem("theme", next);
}

export function toggleTheme(e?: { clientX: number; clientY: number }) {
  const next: Theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!("startViewTransition" in document) || reduce || !e) return setTheme(next);
  const { clientX: x, clientY: y } = e;
  const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  (document as any).startViewTransition(() => setTheme(next)).ready.then(() =>
    document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
      { duration: 520, easing: "cubic-bezier(0.65, 0, 0.35, 1)", pseudoElement: "::view-transition-new(root)" },
    ),
  );
}
// Add to index.css: ::view-transition-old(root), ::view-transition-new(root) { animation: none; mix-blend-mode: normal; }
// Add to index.html <head> before React: <script>document.documentElement.dataset.theme=localStorage.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')</script>
