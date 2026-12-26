import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { getOverride, hasSession, loadConfig, normaliseBase, probe, setBase, setExpiredHandler, signIn, signOut, type RuntimeConfig } from "./api";

type State = "checking" | "disconnected" | "signed-out" | "ready";
interface Connection {
  state: State; config: RuntimeConfig; base: string; expired: boolean;
  connect: (address: string) => Promise<void>; reconnect: () => Promise<void>; login: (token: string) => Promise<void>; logout: () => void;
}
const Ctx = createContext<Connection | null>(null);
export const useConnection = () => useContext(Ctx)!;

export function ConnectionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>("checking");
  const [config, setConfig] = useState<RuntimeConfig>({ apiBaseUrl: "", githubUrl: "" });
  const [base, setBaseState] = useState("");
  const [expired, setExpired] = useState(false);

  const use = useCallback((value: string, remember: boolean) => { setBase(value, remember); setBaseState(value); setState(hasSession() ? "ready" : "signed-out"); }, []);

  const reconnect = useCallback(async () => {
    const c = await loadConfig();
    setConfig(c);
    const candidates = [getOverride(), c.apiBaseUrl, ""].filter((x): x is string => x !== null);
    for (const candidate of new Set(candidates)) {
      let address: string;
      try { address = normaliseBase(candidate); } catch { continue; }
      if (await probe(address)) return use(address, false);
    }
    setBaseState(candidates[0] ?? "");
    setState("disconnected");
  }, [use]);

  useEffect(() => { void reconnect(); }, [reconnect]);
  useEffect(() => setExpiredHandler(() => { setExpired(true); setState("signed-out"); }), []);

  const value = useMemo<Connection>(() => ({
    state, config, base, expired, reconnect,
    connect: async (input) => {
      const address = normaliseBase(input);
      if (!(await probe(address))) throw new Error("No TutuSec QA backend answered at that address. Check that it is running, and that this site is listed in TUTUSEC_CORS_ORIGINS.");
      use(address, true);
    },
    login: async (t) => { await signIn(t); setExpired(false); setState("ready"); },
    logout: () => { signOut(); setState("signed-out"); },
  }), [state, config, base, expired, reconnect, use]);
  return <Ctx value={value}>{children}</Ctx>;
}
