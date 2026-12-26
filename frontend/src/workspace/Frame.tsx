import { DropdownMenu, Popover } from "radix-ui";
import { Bell, ChevronDown, CircleCheck, ClipboardCheck, FileText, History, House, LogOut, Moon, PanelLeft, Plus, Package, ScanSearch, Search, Settings as Cog, ShieldAlert, Sun, TriangleAlert, XCircle, type LucideIcon } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { Logo, Mark } from "@/components/brand";
import { itemClass, menuClass } from "@/components/data";
import { cx } from "@/components/ui";
import { useConnection } from "@/lib/connection";
import { ASSESSMENT_STATUS, dateTime, isActive, plural, total } from "@/lib/format";
import { usePref } from "@/lib/prefs";
import { useAssessments } from "@/lib/queries";

type Item = readonly [string, string, LucideIcon];
const TOP: Item[] = [["Overview", "/app", House], ["Applications", "/app/applications", Package]];
const GROUP: Item[] = [["New assessment", "/app/new", Plus], ["History", "/app/assessments", History], ["Vulnerabilities", "/app/vulnerabilities", ShieldAlert], ["QA results", "/app/qa", ClipboardCheck]];
const row = "flex min-h-11 items-center gap-3 rounded-control px-3 transition-colors";

export function Sidebar({ slim, onSlim, onPick }: { slim?: boolean; onSlim?: () => void; onPick?: () => void }) {
  const { logout } = useConnection();
  const { pathname } = useLocation();
  const inGroup = GROUP.some(([, to]) => pathname.startsWith(to));
  const [open, setOpen] = useState(true);
  const link = ([label, to, Icon]: Item, child = false) => (
    <NavLink key={to} to={to} end={to === "/app"} title={slim ? label : undefined} aria-label={slim ? label : undefined}
      className={({ isActive: on }) => cx(row, slim ? "justify-center px-0" : child && "ml-4", on ? (child && !slim ? "bg-raise font-medium text-ink" : "bg-accent font-medium text-white") : "text-soft hover:bg-raise hover:text-ink")}>
      <Icon className="size-[18px] shrink-0" aria-hidden />{!slim && label}
    </NavLink>);
  return (
    <div className="flex h-full flex-col overflow-y-auto p-4">
      <div className={cx("mb-7 flex min-h-10 items-center gap-2 pt-1", slim ? "flex-col" : "justify-between pl-2")}>
        <Link to="/" aria-label="TutuSec QA home" className="flex">{slim ? <Mark /> : <Logo />}</Link>
        {onSlim && <button onClick={onSlim} aria-label={slim ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!slim} className="grid size-9 place-items-center rounded-control bg-raise text-soft hover:text-ink"><PanelLeft className="size-[18px]" /></button>}
      </div>
      <nav aria-label="Workspace" className="flex flex-col gap-1" onClick={(e) => { if ((e.target as Element).closest("a")) onPick?.(); }}>
        {TOP.map((i) => link(i))}
        {slim ? GROUP.map((i) => link(i)) : (
          <>
            <button type="button" aria-expanded={open} aria-controls={open ? "nav-assessments" : undefined} onClick={() => setOpen(!open)} className={cx(row, inGroup ? "bg-accent font-medium text-white" : "text-soft hover:bg-raise hover:text-ink")}>
              <ScanSearch className="size-[18px]" aria-hidden />Assessments<ChevronDown className={cx("ml-auto size-4 transition-transform", open && "rotate-180")} aria-hidden />
            </button>
            {open && <div id="nav-assessments" className="flex flex-col gap-1">{GROUP.map((i) => link(i, true))}</div>}
          </>)}
        {link(["Reports", "/app/reports", FileText])}
      </nav>
      <div className="mt-auto flex flex-col gap-1 pt-6" onClick={(e) => { if ((e.target as Element).closest("a")) onPick?.(); }}>
        {link(["Settings", "/app/settings", Cog])}
        <button onClick={logout} title={slim ? "Sign out" : undefined} aria-label={slim ? "Sign out" : undefined} className={cx(row, slim && "justify-center px-0", "text-link hover:bg-raise")}><LogOut className="size-[18px]" aria-hidden />{!slim && "Sign out"}</button>
      </div>
    </div>
  );
}

const square = "relative grid size-11 shrink-0 place-items-center rounded-control bg-raise text-soft hover:text-ink";

export function TopBar({ theme, setTheme }: { theme: string; setTheme: (t: string) => void }) {
  const { logout, base } = useConnection();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const find = (e: FormEvent) => { e.preventDefault(); if (q.trim()) { navigate(`/app/vulnerabilities?status=all&q=${encodeURIComponent(q.trim())}`); setQ(""); } };
  return (
    <div className="mb-7 flex items-center gap-2 rounded-card border border-line bg-panel p-2 md:gap-3">
      <form role="search" aria-label="All findings" onSubmit={find} className="relative min-w-0 flex-1 md:max-w-xs"><Search className="absolute top-3 left-3 size-[18px] text-soft" aria-hidden /><input className="field pl-10" type="search" aria-label="Search all findings" placeholder="Search" maxLength={100} value={q} onChange={(e) => setQ(e.target.value)} /></form>
      <div className="ml-auto flex items-center gap-2 md:gap-3">
        <div role="group" aria-label="Theme" className="hidden rounded-control bg-raise p-1 sm:flex">
          {([["light", Sun, "Light theme"], ["dark", Moon, "Dark theme"]] as const).map(([v, Icon, label]) => <button key={v} aria-label={label} aria-pressed={theme === v} onClick={() => setTheme(v)} className={cx("grid size-9 place-items-center rounded-[8px]", theme === v ? "bg-panel text-ink" : "text-soft hover:text-ink")}><Icon className="size-[17px]" /></button>)}
        </div>
        <Notifications />
        <DropdownMenu.Root>
          <DropdownMenu.Trigger aria-label="Account" className="flex h-11 items-center gap-2.5 rounded-control bg-raise p-1.5 pr-2.5 text-left hover:text-ink">
            <span className="grid size-8 place-items-center rounded-[8px] bg-accent text-[13px] font-semibold text-white" aria-hidden>OW</span>
            <span className="hidden text-[13px] leading-tight md:block"><span className="block font-medium">Owner</span><span className="block text-soft">Signed in</span></span><ChevronDown className="size-4 text-soft" aria-hidden />
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal><DropdownMenu.Content align="end" sideOffset={8} className={menuClass}>
            <DropdownMenu.Label className="max-w-64 px-3 py-2 text-[13px] break-all text-soft">{base || location.origin}</DropdownMenu.Label>
            <DropdownMenu.Item className={cx(itemClass, "sm:hidden")} onSelect={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? "Light theme" : "Dark theme"}{theme === "dark" ? <Sun className="size-4" aria-hidden /> : <Moon className="size-4" aria-hidden />}</DropdownMenu.Item>
            <DropdownMenu.Item className={itemClass} onSelect={() => navigate("/app/settings")}>Settings<Cog className="size-4" aria-hidden /></DropdownMenu.Item>
            <DropdownMenu.Item className={cx(itemClass, "text-link")} onSelect={logout}>Sign out<LogOut className="size-4" aria-hidden /></DropdownMenu.Item>
          </DropdownMenu.Content></DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
    </div>
  );
}

/** Assessments that ended. "New" is remembered in this browser. */
function Notifications() {
  const { base } = useConnection();
  const runs = useAssessments();
  const [seen, setSeen] = usePref(`tutusec.seen:${base}`, "");
  const ended = (runs.data ?? []).filter((a) => !isActive(a.status) && a.finished_at).sort((a, b) => b.finished_at!.localeCompare(a.finished_at!)).slice(0, 6);
  const fresh = ended.filter((a) => a.finished_at! > seen).length;
  const [open, setOpen] = useState(false);
  return (
    <Popover.Root open={open} onOpenChange={(o) => { setOpen(o); if (!o && ended[0]) setSeen(ended[0].finished_at!); }}>
      <Popover.Trigger className={square} aria-label={fresh ? `Notifications, ${fresh} new` : "Notifications"}><Bell className="size-[18px]" aria-hidden />{fresh > 0 && <span className="absolute top-2.5 right-2.5 size-2 rounded-full bg-accent" aria-hidden />}</Popover.Trigger>
      <Popover.Portal><Popover.Content align="end" sideOffset={8} collisionPadding={12} aria-label="Notifications" className="z-50 w-[min(22rem,calc(100vw-1.5rem))] rounded-card border border-line-strong bg-card p-2 shadow-xl shadow-black/40">
        <h2 className="px-3 pt-2 pb-1.5 font-medium">Notifications</h2>
        {ended.length ? <ul>{ended.map((a) => {
          const Icon = a.status === "completed" ? CircleCheck : a.status === "completed_with_gaps" ? TriangleAlert : XCircle;
          return <li key={a.id}><Link to={`/app/assessments/${a.id}`} onClick={() => { setSeen(ended[0].finished_at!); setOpen(false); }} className="flex gap-3 rounded-control px-3 py-2.5 hover:bg-raise">
            <Icon className={cx("mt-0.5 size-[18px] shrink-0", a.status === "completed" ? "text-low" : a.status === "completed_with_gaps" ? "text-medium" : "text-critical")} aria-hidden />
            <span className="min-w-0"><span className="block truncate font-medium">{a.application_name}{a.finished_at! > seen && <span className="ml-2 rounded-full bg-accent px-1.5 py-0.5 text-[11px] text-white">New</span>}</span><span className="block text-sm text-soft">{ASSESSMENT_STATUS[a.status]}{a.status.startsWith("completed") && `, ${plural(total(a.counts), "finding")}`}</span><span className="block text-sm text-soft">{dateTime(a.finished_at!)}</span></span>
          </Link></li>; })}</ul>
          : <p className="px-3 pb-3 text-sm text-soft">{runs.isError ? "Notifications could not be loaded." : "You will see a note here when an assessment ends."}</p>}
      </Popover.Content></Popover.Portal>
    </Popover.Root>
  );
}
