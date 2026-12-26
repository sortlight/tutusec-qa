"""Untrusted upload handling: validation, technology detection and guarded extraction.

Uploaded code is only ever read. Nothing in this module, or in the worker, executes it.
"""
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

from .config import Settings, get_settings

ALLOWED = {".zip": "source", ".apk": "android", ".ipa": "ios"}
SKIP_DIRS = {"node_modules", ".git", ".hg", ".svn", "__MACOSX", ".venv", "venv", "__pycache__", ".next/cache"}
# Files with which a project could switch scanner coverage off
SCANNER_CONTROL_FILES = {".semgrepignore", "osv-scanner.toml"}
CHUNK = 1024 * 1024


class UploadError(ValueError):
    """The upload was refused; the message is safe to show."""


def _skipped(parts: tuple[str, ...]) -> bool:
    return any(p in SKIP_DIRS for p in parts[:-1]) or parts[-1] in {".DS_Store", "Thumbs.db"}


def safe_parts(name: str) -> tuple[str, ...]:
    """Normalise an archive entry name or refuse it."""
    if "\x00" in name or "\\" in name:
        raise UploadError(f"The archive contains an unsafe file name: {name[:80]!r}")
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", name):
        raise UploadError(f"The archive contains a path that escapes its folder: {name[:80]!r}")
    if len(p.parts) > 40 or any(len(x.encode()) > 255 for x in p.parts):
        raise UploadError("The archive contains a path that is too deep or too long")
    return p.parts


def _directory_size(path: Path) -> int:
    """Size of the archive's file list, read from its trailer. zipfile loads the whole list into memory before anything
    can be checked, so a file made of millions of empty entries must be refused before it is opened."""
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - 65_557))
        tail = f.read()
        at = tail.rfind(b"PK\x05\x06")
        if at < 0 or len(tail) - at < 22:
            raise UploadError("The file is damaged or is not a valid ZIP-based archive")
        listed = int.from_bytes(tail[at + 12:at + 16], "little")
        z64 = tail.rfind(b"PK\x06\x06", 0, at)
        if z64 >= 0 and at - z64 >= 56:
            listed = max(listed if listed != 0xFFFFFFFF else 0, int.from_bytes(tail[z64 + 40:z64 + 48], "little"))
    return listed


def inspect_archive(path: Path, s: Settings | None = None) -> list[tuple[zipfile.ZipInfo, tuple[str, ...]]]:
    """Check every entry against the limits before anything is written to disk."""
    s = s or get_settings()
    if _directory_size(path) > s.max_entries * 8 * 200:
        raise UploadError("The archive contains too many files")
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError) as e:
        raise UploadError("The file is damaged or is not a valid ZIP-based archive") from e
    keep, seen, total = [], set(), 0
    with zf:
        infos = zf.infolist()
        if not infos:
            raise UploadError("The archive is empty")
        if len(infos) > s.max_entries * 8:
            raise UploadError("The archive contains too many files")
        for i in infos:
            parts = safe_parts(i.filename)
            if not parts or i.is_dir():
                continue
            mode = i.external_attr >> 16
            if mode and stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                raise UploadError(f"The archive contains a link or special file, which is not allowed: {i.filename[:80]!r}")
            if _skipped(parts):
                continue
            if i.flag_bits & 0x1:
                raise UploadError("The archive is password protected. Upload it without a password.")
            key = "/".join(parts).casefold()
            if key in seen:
                raise UploadError(f"The archive contains the same path twice: {i.filename[:80]!r}")
            seen.add(key)
            if i.file_size > s.max_file_mb * CHUNK:
                raise UploadError(f"{i.filename[:80]!r} is larger than the {s.max_file_mb} MB limit for a single file")
            if i.file_size > 1024 * 1024 and i.file_size > max(i.compress_size, 1) * s.max_ratio:
                raise UploadError("The archive has a suspicious compression ratio (possible ZIP bomb)")
            total += i.file_size
            keep.append((i, parts))
            if len(keep) > s.max_entries:
                raise UploadError(f"The archive has more than {s.max_entries:,} files. Leave out build caches and dependencies.")
            if total > s.max_extracted_mb * CHUNK:
                raise UploadError(f"The archive unpacks to more than {s.max_extracted_mb} MB")
        if total > 10 * CHUNK and total > path.stat().st_size * s.max_ratio:
            raise UploadError("The archive has a suspicious compression ratio (possible ZIP bomb)")
    if not keep:
        raise UploadError("The archive has no files to assess. Dependencies and version-control folders are ignored.")
    return keep


def _strip_root(entries):
    """Drop a single wrapping folder so finding locations stay the same between uploads."""
    if all(len(p) > 1 for _, p in entries) and len({p[0] for _, p in entries}) == 1:
        return [(i, p[1:]) for i, p in entries]
    return entries


def extract(path: Path, dest: Path, s: Settings | None = None) -> int:
    """Extract into a fresh directory, counting real bytes rather than trusting archive headers."""
    s = s or get_settings()
    entries = _strip_root(inspect_archive(path, s))
    dest.mkdir(parents=True, mode=0o700)
    root, written = dest.resolve(), 0
    try:
        with zipfile.ZipFile(path) as zf:
            for info, parts in entries:
                if parts[-1] in SCANNER_CONTROL_FILES:
                    continue
                target = root.joinpath(*parts)
                if not target.resolve().is_relative_to(root):
                    raise UploadError("The archive contains a path that escapes its folder")
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with zf.open(info) as src, open(target, "xb") as out:
                    while chunk := src.read(CHUNK):
                        written += len(chunk)
                        if written > s.max_extracted_mb * CHUNK:
                            raise UploadError("The archive unpacks to more data than allowed")
                        out.write(chunk)
                target.chmod(0o600)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError, EOFError) as e:
        raise UploadError("The archive could not be unpacked. It may be damaged or use an unsupported format.") from e
    return len(entries)


# --- Detection --------------------------------------------------------------

LANGS = {
    ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".py": "Python", ".php": "PHP", ".rb": "Ruby", ".go": "Go", ".java": "Java", ".kt": "Kotlin", ".cs": "C#",
    ".rs": "Rust", ".vue": "Vue", ".svelte": "Svelte", ".dart": "Dart", ".swift": "Swift", ".html": "HTML", ".sql": "SQL",
}
NODE_FRAMEWORKS = [
    ("next", "Next.js"), ("nuxt", "Nuxt"), ("@angular/core", "Angular"), ("svelte", "Svelte"), ("vue", "Vue"),
    ("react-native", "React Native"), ("react", "React"), ("express", "Express"), ("fastify", "Fastify"),
    ("@nestjs/core", "NestJS"), ("vite", "Vite"), ("@supabase/supabase-js", "Supabase"), ("firebase", "Firebase"),
]
PY_FRAMEWORKS = [("django", "Django"), ("flask", "Flask"), ("fastapi", "FastAPI")]
LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "requirements.txt", "poetry.lock", "pipfile.lock", "uv.lock",
    "go.mod", "cargo.lock", "composer.lock", "gemfile.lock", "pom.xml", "gradle.lockfile", "pubspec.lock", "packages.lock.json",
}
BACKEND = {"Express", "Fastify", "NestJS", "Django", "Flask", "FastAPI"}


def _read(zf: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int = 2 * CHUNK) -> str:
    with zf.open(info) as f:
        return f.read(limit).decode("utf-8", "replace")


def find_site_root(files: set[str]) -> str | None:
    """Locate a browsable, already-built site. Source that needs a build step does not count."""
    for d in ("dist", "build", "out", "public", "www", "docs", ""):
        index = f"{d}/index.html" if d else "index.html"
        if index in files:
            if d in ("public", "") and any(f in files for f in ("vite.config.js", "vite.config.ts", "package.json")):
                continue  # an un-built template
            return d or "."
    return next((f.rsplit("/", 1)[0] for f in sorted(files) if re.search(r"(^|/)(dist|build|out)/index\.html$", f)), None)


def detect(path: Path, filename: str) -> dict:
    """Work out what was uploaded. Returns kind, technologies, and which assessment categories apply."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise UploadError("Unsupported file type. Upload a .zip, .apk or .ipa file.")
    with open(path, "rb") as f:
        if f.read(4) not in (b"PK\x03\x04", b"PK\x05\x06"):
            raise UploadError(f"The contents do not match a {ext} file")
    entries = inspect_archive(path)
    names = {"/".join(p) for _, p in entries}
    kind = ALLOWED[ext]
    is_apk = "AndroidManifest.xml" in names and ("classes.dex" in names or "resources.arsc" in names)
    is_ipa = any(re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n) for n in names)
    if kind == "android" and not is_apk:
        raise UploadError("This does not look like an Android package: AndroidManifest.xml or compiled code is missing")
    if kind == "ios" and not is_ipa:
        raise UploadError("This does not look like an iOS package: Payload/<name>.app/Info.plist is missing")
    if kind == "source" and (is_apk or is_ipa):
        raise UploadError(f"This looks like a mobile package. Rename it to {'.apk' if is_apk else '.ipa'} and upload it again.")

    out = {"kind": kind, "type": "", "technologies": [], "languages": {}, "lockfiles": [], "api_specs": [],
           "site_root": None, "file_count": len(entries), "categories": [], "notes": []}
    if kind != "source":
        out["type"] = "Android application" if kind == "android" else "iOS application"
        out["technologies"] = ["Android" if kind == "android" else "iOS"]
        out["categories"] = ["security"]
        return out

    entries = _strip_root(entries)
    files = {"/".join(p): i for i, p in entries}
    langs: dict[str, int] = {}
    tech: list[str] = []
    with zipfile.ZipFile(path) as zf:
        try:
            for name, info in files.items():
                base = name.rsplit("/", 1)[-1].lower()
                suffix = Path(base).suffix
                if suffix in LANGS:
                    langs[LANGS[suffix]] = langs.get(LANGS[suffix], 0) + 1
                if base in LOCKFILES:
                    out["lockfiles"].append(name)
                if base == "package.json":
                    try:
                        pkg = json.loads(_read(zf, info))
                        deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
                    except (ValueError, AttributeError, TypeError):
                        deps = {}
                    tech += [label for key, label in NODE_FRAMEWORKS if key in deps]
                    tech.append("Node.js")
                elif base in ("requirements.txt", "pyproject.toml", "pipfile"):
                    text = _read(zf, info).lower()
                    tech += [label for key, label in PY_FRAMEWORKS if re.search(rf"\b{key}\b", text)]
                elif base == "dockerfile" or base.endswith(".dockerfile"):
                    tech.append("Docker")
                elif suffix in (".json", ".yaml", ".yml") and info.file_size < 5 * CHUNK and base not in LOCKFILES:
                    if re.search(r"""(?m)^\s*\{?\s*["']?(openapi|swagger)["']?\s*:\s*["']?[23]\.""", _read(zf, info, 4096)):
                        out["api_specs"].append(name)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as e:
            raise UploadError("The archive could not be read. It may be damaged.") from e
    out["technologies"] = list(dict.fromkeys(tech))
    out["languages"] = dict(sorted(langs.items(), key=lambda kv: -kv[1]))
    out["site_root"] = find_site_root(set(files))
    backend = BACKEND & set(tech)
    if out["api_specs"] and not langs.get("HTML"):
        out["type"] = "API project"
    elif backend and not {"React", "Vue", "Next.js", "Angular", "Svelte"} & set(tech):
        out["type"] = "Backend project"
    elif tech or langs.get("HTML"):
        out["type"] = "Web application"
    else:
        out["type"] = "Source code project"

    cats = ["security", "source", "configuration"]
    if out["lockfiles"]:
        cats.append("dependencies")
    else:
        out["notes"].append("No dependency lockfile was found, so known-vulnerable packages cannot be checked. "
                            "Include package-lock.json, requirements.txt or similar.")
    if out["site_root"]:
        cats += ["functional", "accessibility"]
    else:
        out["notes"].append("No built site was found. Include your dist or build folder, or add a verified target address, "
                            "to run functional and accessibility tests.")
    if out["api_specs"]:
        cats.append("api")
    out["categories"] = cats
    return out
