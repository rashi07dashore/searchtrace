"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { Async, Empty, PageHeader, Pager } from "@/components/common";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { type Page, query, type SessionSummary, useApi } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { useProject } from "@/lib/project";

export function SessionsPage() {
  const project = useProject();
  const [text, setText] = useState("");
  const [offset, setOffset] = useState(0);
  const search = useDeferredValue(text.trim());
  const state = useApi<Page<SessionSummary>>(
    `/sessions${query({ project_id: project, q: search, offset })}`,
  );
  return (
    <>
      <PageHeader title="Sessions" description="One session per task the agent worked on." />
      <Input
        type="search"
        aria-label="Search sessions"
        placeholder="Search tasks and questions"
        className="mb-4 max-w-sm"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setOffset(0);
        }}
      />
      <Async state={state}>
        {(page) =>
          page.total === 0 ? (
            <Empty title={search ? "No sessions match" : "No sessions yet"} />
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Task</TableHead>
                    <TableHead className="hidden sm:table-cell">Project</TableHead>
                    <TableHead className="text-right">Executions</TableHead>
                    <TableHead className="text-right">With failures</TableHead>
                    <TableHead className="hidden md:table-cell">Started</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {page.items.map((item) => (
                    <TableRow key={item.id}>
                      <TableCell className="whitespace-normal">
                        <Link
                          href={`/sessions/${item.id}`}
                          className="hover:text-brand hover:underline"
                        >
                          {item.task_name}
                        </Link>
                        <p className="text-xs text-muted-foreground">{item.original_question}</p>
                      </TableCell>
                      <TableCell className="hidden sm:table-cell">{item.project_name}</TableCell>
                      <TableCell className="text-right tabular-nums">
                        {item.execution_count}
                      </TableCell>
                      <TableCell
                        className={`text-right tabular-nums ${item.failure_count ? "text-dropped" : ""}`}
                      >
                        {item.failure_count}
                      </TableCell>
                      <TableCell className="hidden md:table-cell">
                        {dateTime(item.created_at)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              <Pager page={page} onChange={setOffset} />
            </>
          )
        }
      </Async>
    </>
  );
}
