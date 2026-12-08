import { useEffect, useState } from "react";

/** Current theme name, kept in sync with <html data-theme>. */
export function useThemeName() {
  const read = () => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  const [t, setT] = useState<"light" | "dark">(read);
  useEffect(() => {
    const mo = new MutationObserver(() => setT(read()));
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => mo.disconnect();
  }, []);
  return t;
}
