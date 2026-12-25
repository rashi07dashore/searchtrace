"use client";

import Link from "next/link";
import { Async, Empty, PageHeader, Status } from "@/components/common";
import { ExecutionView } from "@/components/execution-view";
import { type SessionDetail, useApi } from "@/lib/api";
import { dateTime, duration, plural } from "@/lib/format";

export function SessionPage({ id }: { id: string }) {
  const state = useApi<SessionDetail>(`/sessions/${id}`);
  return (
    <>
      <PageHeader
        title={state.data?.task_name ?? "Session"}
        back={{ href: "/sessions", label: "Sessions" }}
        description={
          state.data && (
            <>
              {state.data.original_question && <p>{state.data.original_question}</p>}
              <p className="mt-1 text-xs">
                {state.data.project_name} · {dateTime(state.data.created_at)}
              </p>
            </>
          )
        }
      />
      <Async state={state}>
        {(session) =>
          session.executions.length === 0 ? (
            <Empty title="No searches in this session" />
          ) : (
            <ol className="space-y-3" aria-label="Execution timeline">
              {session.executions.map((record, index) => (
                <li key={record.id}>
                  <details className="group rounded-lg border" open={index === 0}>
                    <summary className="flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-1 rounded-lg px-4 py-3 hover:bg-muted">
                      <span className="text-muted-foreground tabular-nums">{index + 1}</span>
                      <span className="min-w-0 flex-1 font-medium">{record.query}</span>
                      <Status value={record.status} />
                      <span className="text-muted-foreground">
                        {plural(record.snapshot?.result_count ?? 0, "result")} in{" "}
                        {duration(record.duration_ms)}
                      </span>
                    </summary>
                    <div className="border-t p-4">
                      <Link
                        href={`/executions/${record.id}`}
                        className="mb-4 inline-block text-brand hover:underline"
                      >
                        Open this execution
                      </Link>
                      <ExecutionView record={record} />
                    </div>
                  </details>
                </li>
              ))}
            </ol>
          )
        }
      </Async>
    </>
  );
}
