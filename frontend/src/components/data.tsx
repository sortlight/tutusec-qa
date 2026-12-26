import { DropdownMenu } from "radix-ui";
import { Ellipsis } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "./ui";

export const Card4 = ({ children }: { children: ReactNode }) => <dl className="grid grid-cols-2 gap-3 md:gap-4 xl:grid-cols-4">{children}</dl>;

/** `net` is findings found minus findings fixed in the last seven days, from stored assessments. */
export const Stat = ({ label, value, note, net }: { label: string; value: number; note: string; net?: number }) => (
  <div className="min-w-0 rounded-card border border-line bg-card p-4 md:p-5">
    <dt className="text-[15px]">{label}</dt>
    <dd className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1">
      <span className="text-[2rem] leading-none font-medium tracking-tight tabular-nums md:text-[2.4rem]">{value.toLocaleString("en-GB")}</span>
      {!!net && <span title="Found minus fixed in the last 7 days" className={cx("rounded-full px-2 py-0.5 text-[13px] font-medium", net > 0 ? "bg-critical/15 text-link" : "bg-low/15 text-low")}>{net > 0 ? "+" : "−"}{Math.abs(net)}<span className="sr-only"> in the last 7 days</span></span>}
    </dd>
    <dd className="mt-3 text-sm text-soft">{note}</dd>
  </div>
);

export const Pill = ({ children }: { children: ReactNode }) => <span className="inline-flex min-h-7 items-center rounded-full border border-line bg-raise px-2.5 text-[13px]">{children}</span>;

export const TableCard = ({ toolbar, children, footer }: { toolbar?: ReactNode; children: ReactNode; footer?: ReactNode }) => (
  <div className="overflow-hidden rounded-card border border-line bg-panel p-3 md:p-4">
    {toolbar && <div className="mb-4 flex flex-wrap items-center gap-3">{toolbar}</div>}
    {children}
    {footer && <div className="mt-4 px-1">{footer}</div>}
  </div>
);

/** A heading is its text, or its text with extra classes for a column that hides on narrower screens. */
export function Table({ head, label, children }: { head: (string | [string, string])[]; label: string; children: ReactNode }) {
  return (
    <div className="overflow-x-auto"><table aria-label={label} className="w-full table-auto border-collapse text-left text-[14px]">
      <thead className="bg-card text-[12.5px] text-soft"><tr>{head.map((h) => { const [text, extra] = typeof h === "string" ? [h, ""] : h; return <th key={text} scope="col" className={cx("px-3 py-3 font-medium first:rounded-l-control last:rounded-r-control", extra)}>{text === "Actions" ? <span className="sr-only">Actions</span> : text}</th>; })}</tr></thead>
      <tbody className="[&>tr:nth-child(even)]:bg-card [&>tr:hover]:bg-raise [&_td:first-child]:rounded-l-control [&_td:last-child]:rounded-r-control [&_td]:px-3 [&_td]:py-3.5">{children}</tbody>
    </table></div>
  );
}

export const Tabs = ({ value, options, onChange, label }: { value: string; options: readonly (readonly [string, string])[]; onChange: (v: string) => void; label: string }) => (
  <div role="group" aria-label={label} className="flex max-w-full overflow-x-auto rounded-control bg-raise/70 p-1">
    {options.map(([v, text]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)} className={cx("min-h-9 rounded-[8px] px-3.5 text-sm whitespace-nowrap transition-colors", v === value ? "bg-panel font-medium text-ink shadow-sm" : "text-soft hover:text-ink")}>{text}</button>)}
  </div>
);

export const menuClass = "z-50 min-w-48 rounded-control border border-line-strong bg-card p-1.5 shadow-xl shadow-black/40";
export const itemClass = "flex min-h-10 w-full cursor-pointer items-center justify-between gap-6 rounded-[8px] px-3 text-[14px] outline-none data-[highlighted]:bg-raise data-[disabled]:opacity-45";

export const Actions = ({ label, items }: { label: string; items: { text: string; icon: ReactNode; run: () => void; disabled?: boolean }[] }) => (
  <DropdownMenu.Root>
    <DropdownMenu.Trigger className="grid size-9 place-items-center rounded-control border border-line bg-raise text-soft hover:text-ink" aria-label={label}><Ellipsis className="size-4" /></DropdownMenu.Trigger>
    <DropdownMenu.Portal><DropdownMenu.Content align="end" sideOffset={6} className={menuClass}>
      {items.map((i) => <DropdownMenu.Item key={i.text} disabled={i.disabled} onSelect={i.run} className={itemClass}>{i.text}{i.icon}</DropdownMenu.Item>)}
    </DropdownMenu.Content></DropdownMenu.Portal>
  </DropdownMenu.Root>
);
