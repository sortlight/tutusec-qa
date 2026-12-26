import { zip, type Zippable } from "fflate";

/** Folders that are dependencies, caches or history. The backend ignores them too, so leaving them out only saves time. */
export const SKIP = new Set(["node_modules", ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", ".next", ".nuxt", ".cache", ".gradle", ".idea", ".turbo", "Pods"]);
export interface Entry { path: string; file: File }

export const keep = (path: string) => !path.split("/").some((p) => SKIP.has(p)) && !path.endsWith(".DS_Store");

export const fromInput = (files: FileList): Entry[] => [...files].map((file) => ({ path: file.webkitRelativePath || file.name, file })).filter((e) => keep(e.path));

async function walk(entry: FileSystemEntry, prefix = ""): Promise<Entry[]> {
  const path = prefix + entry.name;
  if (!keep(path)) return [];
  if (entry.isFile) return [{ path, file: await new Promise<File>((ok, no) => (entry as FileSystemFileEntry).file(ok, no)) }];
  const reader = (entry as FileSystemDirectoryEntry).createReader();
  const out: Entry[] = [];
  for (;;) { // readEntries returns at most 100 at a time
    const batch = await new Promise<FileSystemEntry[]>((ok, no) => reader.readEntries(ok, no));
    if (!batch.length) return out;
    for (const child of batch) out.push(...(await walk(child, `${path}/`)));
  }
}

/** Reads a drop. Entries must be taken synchronously, because the browser clears the list after the event. */
export async function fromDrop(data: DataTransfer): Promise<{ file: File } | { folder: string; entries: Entry[] }> {
  const items = [...data.items].map((i) => i.webkitGetAsEntry?.()).filter((e): e is FileSystemEntry => !!e);
  const files = [...data.files];
  if (items.some((e) => e.isDirectory)) {
    if (items.length > 1) throw new Error("Drop one folder at a time");
    return { folder: items[0].name, entries: await walk(items[0]) };
  }
  if (files.length !== 1) throw new Error("Drop one file or one folder");
  return { file: files[0] };
}

export async function zipEntries(entries: Entry[], limits: { files: number; bytes: number }): Promise<Blob> {
  if (!entries.length) throw new Error("That folder has no files to test");
  if (entries.length > limits.files) throw new Error(`That folder has more than ${limits.files.toLocaleString("en-GB")} files. Upload only the project's own files.`);
  if (entries.reduce((n, e) => n + e.file.size, 0) > limits.bytes) throw new Error(`That folder is larger than ${Math.round(limits.bytes / 1024 / 1024)} MB. Leave out media and build caches.`);
  const tree: Zippable = {};
  for (const e of entries) tree[e.path] = new Uint8Array(await e.file.arrayBuffer());
  return new Promise((ok, no) => zip(tree, { level: 5 }, (err, out) => (err ? no(new Error("The folder could not be compressed")) : ok(new Blob([out as Uint8Array<ArrayBuffer>], { type: "application/zip" })))));
}
