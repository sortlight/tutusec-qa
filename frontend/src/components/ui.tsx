import { AlertDialog as RAlert, Dialog as RDialog, Switch as RSwitch, Tooltip as RTooltip } from "radix-ui";
import { Check, CircleAlert, Copy, LoaderCircle, X } from "lucide-react";
import { useState, type ButtonHTMLAttributes, type ReactNode } from "react";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

const look = {
  primary: "bg-accent text-white hover:bg-accent-deep font-semibold",
  secondary: "border border-line-strong text-ink hover:bg-raise",
  soft: "bg-raise text-ink hover:bg-line-strong",
  ghost: "text-soft hover:text-ink hover:bg-raise",
  danger: "border border-critical/60 text-ink hover:bg-critical/15",
};
export const buttonClass = (kind: keyof typeof look = "primary", small = false) =>
  cx("inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-control transition-colors disabled:opacity-45 disabled:pointer-events-none",
    small ? "min-h-9 px-3 text-sm" : "min-h-11 px-5", look[kind]);

export function Button({ kind = "primary", small, busy, children, className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof look; small?: boolean; busy?: boolean }) {
  return (
    <button type="button" {...p} disabled={p.disabled || busy} className={cx(buttonClass(kind, small), className)}>
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export const Card = ({ children, className, as: As = "div" }: { children: ReactNode; className?: string; as?: "div" | "section" | "article" }) => (
  <As className={cx("rounded-card border border-line bg-card", className)}>{children}</As>
);

export const Spinner = ({ label = "Loading" }: { label?: string }) => (
  <div role="status" className="flex items-center gap-3 py-16 text-soft"><LoaderCircle className="size-5 animate-spin text-link" aria-hidden />{label}</div>
);

export function ErrorNote({ error, retry, className }: { error: unknown; retry?: () => void; className?: string }) {
  if (!error) return null;
  return (
    <div role="alert" className={cx("flex items-start gap-3 rounded-control border border-critical/45 bg-critical/10 px-4 py-3", className)}>
      <CircleAlert className="mt-0.5 size-5 shrink-0 text-critical" aria-hidden />
      <div className="min-w-0">
        <p className="break-words">{error instanceof Error ? error.message : String(error)}</p>
        {retry && <button onClick={retry} className="mt-1 text-link underline underline-offset-4">Try again</button>}
      </div>
    </div>
  );
}

export const Empty = ({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) => (
  <div className="rounded-card border border-dashed border-line-strong px-6 py-14 md:px-12">
    <h2 className="text-xl">{title}</h2>
    <div className="mt-2 max-w-[56ch] text-soft">{children}</div>
    {action && <div className="mt-6 flex flex-wrap gap-3">{action}</div>}
  </div>
);

export const PageHead = ({ title, children, actions }: { title: ReactNode; children?: ReactNode; actions?: ReactNode }) => (
  <header className="mb-8 flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
    <div className="min-w-0">
      <h1 className="text-[1.9rem] break-words md:text-[2.2rem]">{title}</h1>
      {children && <div className="mt-2 max-w-[68ch] text-soft">{children}</div>}
    </div>
    {actions && <div className="flex flex-wrap gap-3">{actions}</div>}
  </header>
);

/** An explained term: dotted underline, definition on hover, focus or tap. */
export function Term({ children, tip }: { children: ReactNode; tip: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <RTooltip.Provider delayDuration={150}>
      <RTooltip.Root open={open} onOpenChange={setOpen}>
        <RTooltip.Trigger asChild>
          <button type="button" onClick={() => setOpen(true)} className="cursor-help text-left underline decoration-soft/60 decoration-dotted underline-offset-4">{children}</button>
        </RTooltip.Trigger>
        <RTooltip.Portal>
          <RTooltip.Content sideOffset={6} collisionPadding={12} className="z-50 max-w-72 rounded-control border border-line-strong bg-raise px-3 py-2 text-sm text-ink shadow-lg shadow-black/50">{tip}</RTooltip.Content>
        </RTooltip.Portal>
      </RTooltip.Root>
    </RTooltip.Provider>
  );
}

const overlay = "fixed inset-0 z-40 bg-black/70";
const sheet = "fixed left-1/2 top-1/2 z-50 max-h-[88dvh] w-[min(560px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-card border border-line-strong bg-panel p-6 md:p-7 focus:outline-none";

export function Dialog({ open, onOpenChange, title, description, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; description?: string; children: ReactNode }) {
  return (
    <RDialog.Root open={open} onOpenChange={onOpenChange}>
      <RDialog.Portal>
        <RDialog.Overlay className={overlay} />
        <RDialog.Content className={sheet} {...(description ? {} : { "aria-describedby": undefined })}>
          <RDialog.Title className="pr-10 text-xl font-semibold tracking-tight">{title}</RDialog.Title>
          {description && <RDialog.Description className="mt-1.5 text-soft">{description}</RDialog.Description>}
          <RDialog.Close className="absolute right-4 top-4 grid size-9 place-items-center rounded-control text-soft hover:bg-raise hover:text-ink" aria-label="Close"><X className="size-5" /></RDialog.Close>
          <div className="mt-6">{children}</div>
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}

/** Confirmation for actions that cannot be undone. Stays open and shows the reason if the action fails. */
export function Confirm({ trigger, title, body, action, typed, onConfirm }: { trigger: ReactNode; title: string; body: string; action: string; typed?: string; onConfirm: () => Promise<unknown> }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const run = async () => {
    setBusy(true); setError(null);
    try { await onConfirm(); setOpen(false); } catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <RAlert.Root open={open} onOpenChange={(o) => { setOpen(o); setText(""); setError(null); }}>
      <RAlert.Trigger asChild>{trigger}</RAlert.Trigger>
      <RAlert.Portal>
        <RAlert.Overlay className={overlay} />
        <RAlert.Content className={sheet}>
          <RAlert.Title className="text-xl font-semibold tracking-tight">{title}</RAlert.Title>
          <RAlert.Description className="mt-2 text-soft">{body}</RAlert.Description>
          {typed && (
            <label className="mt-5 block"><span className="mb-1.5 block">Type {typed} to confirm</span>
              <input className="field" value={text} onChange={(e) => setText(e.target.value)} autoComplete="off" /></label>
          )}
          <ErrorNote error={error} className="mt-4" />
          <div className="mt-7 flex justify-end gap-3">
            <RAlert.Cancel asChild><Button kind="secondary">Keep it</Button></RAlert.Cancel>
            <Button kind="danger" busy={busy} disabled={!!typed && text !== typed} onClick={run}>{action}</Button>
          </div>
        </RAlert.Content>
      </RAlert.Portal>
    </RAlert.Root>
  );
}

export const Switch = ({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) => (
  <RSwitch.Root checked={checked} onCheckedChange={onChange} disabled={disabled} aria-label={label}
    className="relative h-6 w-11 shrink-0 rounded-full border border-line-strong bg-night transition-colors disabled:opacity-40 data-[state=checked]:border-accent data-[state=checked]:bg-accent">
    <RSwitch.Thumb className="block size-[18px] translate-x-[3px] rounded-full bg-soft transition-transform data-[state=checked]:translate-x-[21px] data-[state=checked]:bg-white" />
  </RSwitch.Root>
);

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setState("done"); } catch { setState("failed"); }
    setTimeout(() => setState("idle"), 2500);
  };
  return (
    <Button kind="secondary" small onClick={copy} aria-live="polite">
      {state === "done" ? <Check className="size-4" /> : <Copy className="size-4" />}
      {state === "done" ? "Copied" : state === "failed" ? "Select the text and copy it" : label}
    </Button>
  );
}

export const Code = ({ children, label }: { children: string; label?: string }) => (
  <pre tabIndex={0} aria-label={label ?? "Code"} className="max-h-96 overflow-auto rounded-control border border-line bg-night p-4 font-mono text-[12.5px] leading-relaxed whitespace-pre-wrap break-words text-ink/90">{children}</pre>
);

export const Bar = ({ value, label }: { value: number | null; label: string }) => (
  <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={value === null ? undefined : Math.round(value * 100)} className="h-1.5 overflow-hidden rounded-full bg-raise">
    <div className={cx("h-full rounded-full bg-accent transition-[width] duration-300", value === null && "w-1/3 animate-pulse")} style={value === null ? undefined : { width: `${value * 100}%` }} />
  </div>
);
