import { unzipSync, strFromU8 } from "fflate";
import { describe, expect, it, vi } from "vitest";
import { ApiError, api, hasSession, normaliseBase, probe, setBase, signIn, signOut } from "@/lib/api";
import { keep, zipEntries, type Entry } from "@/lib/folder";
import { duration, plural, total } from "@/lib/format";

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("backend address", () => {
  it("accepts https and local http, and cleans the address", () => {
    expect(normaliseBase(" https://api.example.com/api/ ")).toBe("https://api.example.com");
    expect(normaliseBase("http://localhost:8080")).toBe("http://localhost:8080");
    expect(normaliseBase("")).toBe("");
  });
  it.each(["http://api.example.com", "ftp://x.example", "nonsense", "https://user:pw@example.com"])("refuses %s", (x) => expect(() => normaliseBase(x)).toThrow());
  it("does not mistake a static host for a backend", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response("<html></html>"));
    expect(await probe("")).toBe(false);
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(reply({ service: "tutusec-qa" }));
    expect(await probe("")).toBe(true);
  });
});

describe("session", () => {
  it("never sends one backend's token to another", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () => reply({ token: "abc", expires_at: Date.now() / 1000 + 60 }));
    setBase("https://one.example");
    await signIn("secret");
    expect(hasSession()).toBe(true);
    await api.get("/status");
    expect((fetch.mock.lastCall![1]!.headers as Record<string, string>).Authorization).toBe("Bearer abc");
    setBase("https://two.example");
    expect(hasSession()).toBe(false);
    await api.get("/status");
    expect(fetch.mock.lastCall![1]!.headers).not.toHaveProperty("Authorization");
    setBase("https://one.example"); signOut(); setBase("");
  });
  it("explains a backend that does not answer", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(api.get("/status")).rejects.toThrow("The backend did not answer");
  });
  it("shows the backend's own message", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(reply({ detail: "Verify the target first" }, 409));
    await expect(api.post("/x")).rejects.toEqual(new ApiError("Verify the target first", 409));
  });
});

describe("folder upload", () => {
  const e = (path: string, text: string): Entry => ({ path, file: Object.assign(new File([text], "f"), { arrayBuffer: async () => new TextEncoder().encode(text).buffer }) });
  it("leaves out dependencies and history", () => {
    expect(["a/src/x.js", "a/.env", "a/node_modules/y/i.js", "a/.git/config"].filter(keep)).toEqual(["a/src/x.js", "a/.env"]);
  });
  it("builds a real ZIP and enforces limits", async () => {
    const blob = await zipEntries([e("a/x.js", "hello")], { files: 5, bytes: 100 });
    const data = await new Promise<ArrayBuffer>((ok) => { const r = new FileReader(); r.onload = () => ok(r.result as ArrayBuffer); r.readAsArrayBuffer(blob); });
    expect(strFromU8(unzipSync(new Uint8Array(data))["a/x.js"])).toBe("hello");
    await expect(zipEntries([e("a", "1"), e("b", "2")], { files: 1, bytes: 100 })).rejects.toThrow("more than 1 files");
    await expect(zipEntries([e("a", "x".repeat(50))], { files: 5, bytes: 10 })).rejects.toThrow("larger than");
    await expect(zipEntries([], { files: 5, bytes: 10 })).rejects.toThrow("no files");
  });
});

it("formats numbers", () => {
  expect(plural(1, "finding")).toBe("1 finding");
  expect(plural(1200, "finding")).toBe("1,200 findings");
  expect(total({ critical: 1, low: 2 })).toBe(3);
  expect(duration("2026-01-01T00:00:00Z", "2026-01-01T00:01:05Z")).toBe("1 min 5 s");
});
