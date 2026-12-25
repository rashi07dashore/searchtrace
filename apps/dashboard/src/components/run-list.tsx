import Link from "next/link";
import { Status } from "@/components/common";
import type { CaseRun } from "@/lib/api";
import { dateTime } from "@/lib/format";

const hasChanges = ({ overrides }: CaseRun) =>
  !!overrides.query || Object.keys(overrides.parameters ?? {}).length > 0;

/** Runs across cases, for the overview. */
export function RunList({ items }: { items: CaseRun[] }) {
  return (
    <ul className="divide-y rounded-lg border">
      {items.map((run) => (
        <li key={run.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div>
            <Link
              href={`/reproduction-cases/${run.reproduction_case_id}`}
              className="font-medium hover:text-brand hover:underline"
            >
              {run.case_name}
            </Link>
            <p className="mt-0.5 text-muted-foreground">
              {hasChanges(run) && "With changes: "}
              {run.result.summary}
            </p>
          </div>
          <div className="flex items-center gap-3 text-xs text-muted-foreground">
            <Status value={run.status} />
            <span>{dateTime(run.created_at)}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}
