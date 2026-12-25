"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { Async, PageHeader } from "@/components/common";
import { ExecutionView } from "@/components/execution-view";
import { buttonVariants } from "@/components/ui/button";
import { type ExecutionDetail, useApi } from "@/lib/api";

const watchHash = (listener: () => void) => {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
};

export function ExecutionPage({ id }: { id: string }) {
  const state = useApi<ExecutionDetail>(`/executions/${id}`);
  // Evidence links end with the ID of the record they cite.
  const hash = useSyncExternalStore(
    watchHash,
    () => window.location.hash.slice(1),
    () => "",
  );
  return (
    <>
      <PageHeader
        title={state.data ? state.data.record.execution_name : "Execution"}
        back={{ href: "/executions", label: "Executions" }}
        description={
          state.data && (
            <Link
              href={`/sessions/${state.data.record.session_id}`}
              className="hover:text-foreground hover:underline"
            >
              {state.data.project_name} · {state.data.task_name}
            </Link>
          )
        }
      >
        {state.data && (
          <Link
            href={`/experiments/new?execution=${id}`}
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            Experiment
          </Link>
        )}
      </PageHeader>
      <Async state={state}>
        {(detail) => <ExecutionView record={detail.record} highlight={hash} />}
      </Async>
    </>
  );
}
