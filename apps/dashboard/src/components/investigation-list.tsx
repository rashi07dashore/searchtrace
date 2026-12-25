import Link from "next/link";
import { DataSource } from "@/components/common";
import type { InvestigationSummary } from "@/lib/api";
import { dateTime, FAILURE_TYPES, plural } from "@/lib/format";

export function InvestigationList({ items }: { items: InvestigationSummary[] }) {
  return (
    <ul className="divide-y rounded-lg border">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
          <div className="min-w-0">
            <Link
              href={`/investigations/${item.id}`}
              className="font-medium hover:text-brand hover:underline"
            >
              {FAILURE_TYPES[item.failure_type]}: {item.task_name}
            </Link>
            <p className="mt-0.5 max-w-prose text-muted-foreground">
              {item.description || item.summary}
            </p>
          </div>
          <div className="flex items-center gap-3 text-xs text-muted-foreground">
            <DataSource value={item.data_source} />
            <span>{plural(item.difference_count, "difference")}</span>
            <span>{dateTime(item.created_at)}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}
