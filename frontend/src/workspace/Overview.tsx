import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cap, FindingStrip } from "@/components/severity";
import { Card4, Stat } from "@/components/data";
import { buttonClass, Empty, PageHead } from "@/components/ui";
import { date, dateTime, plural, SEVERITY_COLOR, total } from "@/lib/format";
import { useOverview, useSummary } from "@/lib/queries";
import { SEVERITIES, type Overview as Data } from "@/lib/types";
import { AssessmentRows, FindingRows, Load, Section } from "./shared";

export function Overview() {
  const q = useOverview();
  return (
    <>
      <PageHead title="Overview" actions={<Link to="/app/new" className={buttonClass()}>New assessment</Link>} />
      <Load q={q}>{(d) => (d.recent.length || d.assessments_completed ? <Board d={d} /> : (
        <Empty title="No assessments yet" action={<><Link to="/app/new" className={buttonClass()}>Test an application</Link><Link to="/#demo" className={buttonClass("secondary")}>Explore demo</Link></>}>
          <p>Upload a project folder, ZIP, APK or IPA. Your findings, their severity and what to fix first will appear here.</p>
          <p className="mt-3">To try it out, use <span className="font-mono text-[13px] text-ink">samples/demo-shop</span> from the project folder. It is a small shop with known problems.</p>
        </Empty>))}</Load>
    </>
  );
}

function Board({ d }: { d: Data }) {
  const open = total(d.open_by_severity);
  const net = useSummary().data;
  return (
    <>
      <Card4>
        <Stat label="Unresolved findings" value={open} net={net && SEVERITIES.reduce((n, s) => n + net[s].found - net[s].fixed, 0)} note={`${plural(d.open_by_severity.critical ?? 0, "critical", "critical")}, ${d.open_by_severity.high ?? 0} high`} />
        <Stat label="Findings resolved" value={d.resolved} note="Verified by a repeat test or marked by you" />
        <Stat label="Applications tested" value={d.applications_tested} note={`Of ${d.applications} added`} />
        <Stat label="Assessments completed" value={d.assessments_completed} note={d.recent[0] ? `Last started ${date(d.recent[0].created_at)}` : "None yet"} />
      </Card4>
      <section className="mt-4 rounded-card border border-line bg-panel p-5 md:p-7" aria-labelledby="open-findings">
        <h2 id="open-findings" className="mb-6 text-xl">{open ? "Unresolved findings by severity" : "No open findings"}</h2>
        <FindingStrip counts={d.open_by_severity} height={64} />
        {!open && <p className="mt-6 max-w-[60ch] text-soft">Nothing is open from the tests that ran. This does not mean your applications have no vulnerabilities.</p>}
      </section>
      {!!d.attention.length && <Section title="Fix these first" aside={<Link to="/app/vulnerabilities" className="text-link hover:underline">All vulnerabilities</Link>}><FindingRows items={d.attention} /></Section>}
      <Section title="Recent assessments" aside={<Link to="/app/assessments" className="text-link hover:underline">All assessments</Link>}><AssessmentRows items={d.recent} /></Section>
      {d.history.length > 1 && <Section title="Findings in each assessment"><History d={d} /></Section>}
    </>
  );
}

function History({ d }: { d: Data }) {
  const rows = d.history.map((h) => ({ id: h.id, name: h.application, at: h.at, ...h.counts }));
  const oneDay = new Set(rows.map((r) => date(r.at))).size === 1;
  const label = new Map(rows.map((r) => [r.id, oneDay ? dateTime(r.at).slice(-5) : date(r.at).replace(/ \d{4}$/, "")]));
  return (
    <div className="relative rounded-card border border-line bg-card p-5 md:p-7">
      <ul className="mb-5 flex flex-wrap gap-x-5 gap-y-1 text-sm text-soft" aria-label="Legend">{SEVERITIES.map((s) => <li key={s} className="flex items-center gap-2"><span className="size-2.5 rounded-[2px]" style={{ background: SEVERITY_COLOR[s] }} />{cap(s)}</li>)}</ul>
      <div className="h-64" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ left: -22, right: 0, top: 4, bottom: 0 }} barCategoryGap="28%">
            <XAxis dataKey="id" tickFormatter={(id: string) => label.get(id) ?? ""} tick={{ fill: "var(--color-soft)", fontSize: 12 }} axisLine={{ stroke: "var(--color-line-strong)" }} tickLine={false} />
            <YAxis allowDecimals={false} tick={{ fill: "var(--color-soft)", fontSize: 12 }} axisLine={false} tickLine={false} />
            <Tooltip cursor={{ fill: "var(--color-line)" }} content={({ active, payload }) => {
              const r = active && payload?.[0]?.payload as (typeof rows)[number] | undefined;
              return r ? <div className="rounded-control border border-line-strong bg-raise px-3 py-2 text-sm"><p className="font-medium">{r.name}</p><p className="text-soft">{dateTime(r.at)}</p>{SEVERITIES.filter((s) => r[s]).map((s) => <p key={s}>{cap(s)}: {r[s]}</p>)}</div> : null;
            }} />
            {[...SEVERITIES].reverse().map((s) => <Bar key={s} dataKey={s} stackId="a" fill={SEVERITY_COLOR[s]} stroke="var(--color-card)" strokeWidth={1.5} maxBarSize={44} isAnimationActive={false} />)}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="sr-only"><table><caption>Findings in each assessment</caption><thead><tr><th>Assessment</th>{SEVERITIES.map((s) => <th key={s}>{cap(s)}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}><th>{r.name}, {dateTime(r.at)}</th>{SEVERITIES.map((s) => <td key={s}>{r[s] ?? 0}</td>)}</tr>)}</tbody></table></div>
    </div>
  );
}
