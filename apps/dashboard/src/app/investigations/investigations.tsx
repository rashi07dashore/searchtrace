"use client";

import { useState } from "react";
import { Async, Empty, PageHeader, Pager } from "@/components/common";
import { InvestigationList } from "@/components/investigation-list";
import { type InvestigationSummary, type Page, query, useApi } from "@/lib/api";
import { useProject } from "@/lib/project";

export function InvestigationsPage() {
  const project = useProject();
  const [offset, setOffset] = useState(0);
  const state = useApi<Page<InvestigationSummary>>(
    `/investigations${query({ project_id: project, offset })}`,
  );
  return (
    <>
      <PageHeader
        title="Investigations"
        description="Failed runs, compared with a run that worked."
      />
      <Async state={state}>
        {(page) =>
          page.total === 0 ? (
            <Empty title="No investigations yet">
              Select two executions, compare them, then choose Create investigation.
            </Empty>
          ) : (
            <>
              <InvestigationList items={page.items} />
              <Pager page={page} onChange={setOffset} />
            </>
          )
        }
      </Async>
    </>
  );
}
