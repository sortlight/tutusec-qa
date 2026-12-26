/** API client. The session token lives in sessionStorage under the backend's own address, so it is never sent to another one. */
const BASE_KEY = "tutusec.backend";
const tokenKey = (base: string) => `tutusec.session:${base || location.origin}`;

export interface RuntimeConfig { apiBaseUrl: string; githubUrl: string }
export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

let base = "";
let onExpired = () => {};
export const setExpiredHandler = (fn: () => void) => { onExpired = fn; };
export const getBase = () => base;
export const getOverride = () => localStorage.getItem(BASE_KEY);

export async function loadConfig(): Promise<RuntimeConfig> {
  try {
    const r = await fetch("/config.json", { cache: "no-cache" });
    const c = await r.json();
    return { apiBaseUrl: String(c.apiBaseUrl ?? ""), githubUrl: /^https:\/\//.test(c.githubUrl ?? "") ? c.githubUrl : "" };
  } catch {
    return { apiBaseUrl: "", githubUrl: "" };
  }
}

/** Accept an https address, or http only for this computer, because a token must not travel unencrypted. */
export function normaliseBase(input: string): string {
  const raw = input.trim();
  if (!raw) return "";
  let u: URL;
  try { u = new URL(raw); } catch { throw new Error("Enter a full address, for example https://api.example.com"); }
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(u.hostname);
  if (u.protocol !== "https:" && !(u.protocol === "http:" && local)) throw new Error("Use an https address. Plain http is only allowed for localhost.");
  if (u.username || u.password) throw new Error("Remove the username and password from the address");
  return (u.origin + u.pathname).replace(/\/+$/, "").replace(/\/api$/, "");
}

export function setBase(value: string, remember = false) {
  base = value;
  if (remember) value ? localStorage.setItem(BASE_KEY, value) : localStorage.removeItem(BASE_KEY);
}

/** True only if a TutuSec QA backend answers. A static host that returns its own page for every path does not count. */
export async function probe(candidate: string): Promise<boolean> {
  try {
    const r = await fetch(`${candidate}/api/health`, { signal: AbortSignal.timeout(6000) });
    return r.ok && (await r.json()).service === "tutusec-qa";
  } catch {
    return false;
  }
}

export const hasSession = () => {
  const [, exp] = (sessionStorage.getItem(tokenKey(base)) ?? "").split("|");
  return Number(exp) * 1000 > Date.now();
};
const token = () => (sessionStorage.getItem(tokenKey(base)) ?? "").split("|")[0];
export const signOut = () => sessionStorage.removeItem(tokenKey(base));

export async function signIn(accessToken: string) {
  const r = await request<{ token: string; expires_at: number }>("POST", "/session", { access_token: accessToken });
  sessionStorage.setItem(tokenKey(base), `${r.token}|${r.expires_at}`);
}

async function fail(r: Response): Promise<never> {
  let detail = "";
  try { detail = String((await r.json()).detail ?? ""); } catch { /* not JSON */ }
  if (r.status === 401 && hasSession()) { signOut(); onExpired(); }
  throw new ApiError(detail || `The server answered with status ${r.status}`, r.status);
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  if (token()) headers.Authorization = `Bearer ${token()}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let r: Response;
  try {
    r = await fetch(`${base}/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError("The backend did not answer. Check that it is running and try again.", 0);
  }
  return r.ok ? r : fail(r);
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await send(method, path, body);
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b: unknown = {}) => request<T>("POST", p, b),
  put: <T>(p: string, b: unknown) => request<T>("PUT", p, b),
  patch: <T>(p: string, b: unknown) => request<T>("PATCH", p, b),
  del: <T = void>(p: string) => request<T>("DELETE", p),
  blob: async (p: string) => {
    const r = await send("GET", p);
    const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1];
    return { blob: await r.blob(), name };
  },
};

export async function download(path: string, fallback: string) {
  const { blob, name } = await api.blob(path);
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name ?? fallback });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function upload<T>(path: string, file: Blob, name: string, onProgress: (fraction: number) => void) {
  const xhr = new XMLHttpRequest();
  const promise = new Promise<T>((resolve, reject) => {
    xhr.open("POST", `${base}/api${path}?filename=${encodeURIComponent(name)}`);
    xhr.setRequestHeader("Authorization", `Bearer ${token()}`);
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let body: { detail?: string } = {};
      try { body = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
      if (xhr.status === 401) { signOut(); onExpired(); }
      xhr.status < 300 ? resolve(body as T) : reject(new ApiError(body.detail || `The upload failed with status ${xhr.status}`, xhr.status));
    };
    xhr.onerror = () => reject(new ApiError("The upload was interrupted. Check that the backend is running and try again.", 0));
    xhr.onabort = () => reject(new ApiError("Upload cancelled", 0));
    xhr.send(file);
  });
  return { promise, cancel: () => xhr.abort() };
}
