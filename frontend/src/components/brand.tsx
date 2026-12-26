import { cx } from "./ui";

export const Mark = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 24 24" className={cx("size-6 text-accent", className)} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" aria-hidden>
    <path d="M12 2l8.5 3.4v7.1c0 4.9-3.7 8.3-8.5 9.7-4.8-1.4-8.5-4.8-8.5-9.7V5.4z" /><path d="M8 12l3 3 5.2-5.8" />
  </svg>
);
export const Logo = ({ className }: { className?: string }) => (
  <span className={cx("inline-flex items-center gap-2.5 whitespace-nowrap text-[1.06rem] font-semibold tracking-tight", className)}><Mark />TutuSec QA</span>
);
