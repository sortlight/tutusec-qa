import { Plus } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { Tabs } from "@/components/data";
import { buttonClass, Empty, PageHead } from "@/components/ui";
import { isActive, isFinished } from "@/lib/format";
import { useAssessments } from "@/lib/queries";
import type { Assessment } from "@/lib/types";
import { AssessmentRows, Load } from "./shared";

const TABS = [["", "All"], ["active", "Active"], ["completed", "Completed"], ["stopped", "Failed or cancelled"]] as const;
const MATCH: Record<string, (a: Assessment) => boolean> = { active: (a) => isActive(a.status), completed: (a) => isFinished(a.status), stopped: (a) => a.status === "failed" || a.status === "cancelled" };

export function HistoryPage() {
  const q = useAssessments();
  const [params, setParams] = useSearchParams();
  const tab = params.get("show") ?? "";
  const start = <Link to="/app/new" className={buttonClass()}><Plus className="size-4" aria-hidden />New assessment</Link>;
  return (
    <>
      <PageHead title="Assessment history" actions={start}>Every assessment, newest first.</PageHead>
      <Load q={q}>{(all) => {
        if (!all.length) return <Empty title="No assessments yet" action={start}>Upload an application to run the first one.</Empty>;
        const items = all.filter(MATCH[tab] ?? (() => true));
        const tabs = <Tabs label="Show" value={tab} options={TABS} onChange={(v) => setParams(v ? { show: v } : {}, { replace: true })} />;
        return items.length ? <AssessmentRows items={items} toolbar={tabs} /> : <>{tabs}<p className="mt-6 text-soft">No assessments in this list.</p></>;
      }}</Load>
    </>
  );
}
