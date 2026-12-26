import { useEffect, useState, useSyncExternalStore } from "react";

const read = (key: string) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key: string, value: string) => { try { localStorage.setItem(key, value); } catch { /* private browsing */ } };

/** A preference that survives a reload on this browser. */
export function usePref(key: string, initial: string) {
  const [value, set] = useState(() => read(key) ?? initial);
  return [value, (v: string) => { write(key, v); set(v); }] as const;
}

/** Applies the chosen theme while the workspace is open. The public pages stay dark. */
export function useTheme() {
  const [theme, setTheme] = usePref("tutusec.theme", "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    return () => { delete document.documentElement.dataset.theme; };
  }, [theme]);
  return [theme, setTheme] as const;
}

const wide = () => matchMedia("(min-width: 1180px)");
const onWide = (cb: () => void) => { const m = wide(); m.addEventListener("change", cb); return () => m.removeEventListener("change", cb); };
/** True when there is room for a table. Smaller screens get a list with the same content. */
export const useWide = () => useSyncExternalStore(onWide, () => wide().matches);
