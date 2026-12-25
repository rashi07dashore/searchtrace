"use client";

import Link from "next/link";
import { useState } from "react";
import { Async, DataSource, Empty, PageHeader, Pager, Status } from "@/components/common";
import { type CaseSummary, type Page, query, useApi } from "@/lib/api";
import { plural } from "@/lib/format";
import { useProject } from "@/lib/project";

export function CasesPage() {
  const project = useProject();
  const [offset, setOffset] = useState(0);
  const state = useApi<Page<CaseSummary>>(
    `/reproduction-cases${query({ project_id: project, offset })}`,
  );
  return (
    <>
      <PageHeader
        title="Reproduction cases"
        description="Saved searches with expectations. Run them again to verify a fix."
      />
      <Async state={state}>
        {(page) =>
          page.total === 0 ? (
            <Empty title="No reproduction cases yet">
              Open an{" "}
              <Link href="/investigations" className="text-brand hover:underline">
                investigation
              </Link>{" "}
              and convert it to a regression test.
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
                        href={`/reproduction-cases/${item.id}`}
                        className="font-medium hover:text-brand hover:underline"
                      >
                        {item.name}
                      </Link>
                      <p className="mt-0.5 text-muted-foreground">{item.query}</p>
                    </div>
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <DataSource value={item.data_source} />
                      <span>{plural(item.run_count, "run")}</span>
                      {item.last_status ? <Status value={item.last_status} /> : item.run_count ? (
                        "Only tried with changes"
                      ) : (
                        "Never run"
                      )}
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
