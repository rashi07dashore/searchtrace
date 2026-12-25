"use client";

import Link from "next/link";
import { useState } from "react";
import { Async, DataSource, Empty, PageHeader, Pager } from "@/components/common";
import { type ExperimentSummary, type Page, query, useApi } from "@/lib/api";
import { dateTime, plural } from "@/lib/format";
import { useProject } from "@/lib/project";

export function ExperimentsPage() {
  const project = useProject();
  const [offset, setOffset] = useState(0);
  const state = useApi<Page<ExperimentSummary>>(
    `/experiments${query({ project_id: project, offset })}`,
  );
  return (
    <>
      <PageHeader
        title="Experiments"
        description="Repeat one search with changed settings and see what each change does."
      />
      <Async state={state}>
        {(page) =>
          page.total === 0 ? (
            <Empty title="No experiments yet">
              Open an{" "}
              <Link href="/executions" className="text-brand hover:underline">
                execution
              </Link>{" "}
              and choose Experiment.
            </Empty>
          ) : (
            <>
              <ul className="divide-y rounded-lg border">
                {page.items.map((item) => (
                  <li
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                  >
                    <div className="min-w-0">
                      <Link
                        href={`/experiments/${item.id}`}
                        className="font-medium hover:text-brand hover:underline"
                      >
                        {item.name}
                      </Link>
                      <p className="mt-0.5 text-muted-foreground">{item.query}</p>
                    </div>
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <DataSource value={item.data_source} />
                      <span>{plural(item.variant_count, "variant")}</span>
                      <span>{dateTime(item.created_at)}</span>
                    </div>
                  </li>
                ))}
              </ul>
              <Pager page={page} onChange={setOffset} />
            </>
          )
        }
      </Async>
    </>
  );
}
