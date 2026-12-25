"use client";

import Link from "next/link";
import { useState } from "react";
import {
  Async,
  DataSource,
  Empty,
  ErrorText,
  PageHeader,
  Section,
  Status,
  Url,
} from "@/components/common";
import {
  type Changes,
  countChanges,
  NO_CHANGES,
  RequestEditor,
  toOverrides,
} from "@/components/request-editor";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  type CaseDetail,
  type CaseRun,
  type ExecutionSummary,
  type Page,
  post,
  query,
  useApi,
} from "@/lib/api";
import { dateTime, flatten, plural, show } from "@/lib/format";

export function CasePage({ id }: { id: string }) {
  const state = useApi<CaseDetail>(`/reproduction-cases/${id}`);
  const item = state.data;
  return (
    <>
      <PageHeader
        title={item?.name ?? "Reproduction case"}
        back={{ href: "/reproduction-cases", label: "Reproduction cases" }}
        description={
          item && (
            <span className="flex flex-wrap items-center gap-3">
              <DataSource value={item.data_source} />
              {item.project_name}
              {item.failure_report_id && (
                <Link
                  href={`/investigations/${item.failure_report_id}`}
                  className="text-brand hover:underline"
                >
                  From an investigation
                </Link>
              )}
            </span>
          )
        }
      />
      <Async state={state}>{(data) => <Detail item={data} onRun={state.reload} />}</Async>
    </>
  );
}

function Detail({ item, onRun }: { item: CaseDetail; onRun: () => void }) {
  const expected = item.expectations;
  const rules: [string, React.ReactNode][] = [];
  const urls = (values: string[]) =>
    values.map((url) => <Url key={url} url={url} className="block" />);
  if (expected.expected_urls?.length) {
    rules.push([
      expected.min_expected_sources
        ? `At least ${expected.min_expected_sources} of these sources`
        : "These sources",
      urls(expected.expected_urls),
    ]);
  }
  if (expected.expected_domains?.length) {
    rules.push(["These domains", expected.expected_domains.join(", ")]);
  }
  if (expected.top_k) rules.push(["Within the top", expected.top_k]);
  if (expected.excluded_domains?.length) {
    rules.push(["Nothing from", expected.excluded_domains.join(", ")]);
  }
  if (expected.min_results != null) rules.push(["Fewest results", expected.min_results]);
  if (expected.max_results != null) rules.push(["Most results", expected.max_results]);
  if (expected.required_citations?.length) {
    rules.push(["Citations", urls(expected.required_citations)]);
  }
  if (item.snapshot_as_of) rules.push(["Content as of", item.snapshot_as_of]);

  return (
    <>
      <div className="mb-8 grid gap-3 lg:grid-cols-2">
        <div className="rounded-lg border p-4">
          <h2 className="mb-2 text-xs text-muted-foreground">Request</h2>
          <p className="mb-3">{item.query}</p>
          <dl className="space-y-1 font-mono text-xs">
            {flatten(item.search_parameters).map(([path, value]) => (
              <div key={path} className="flex flex-wrap gap-2">
                <dt className="text-muted-foreground">{path || "defaults"}</dt>
                <dd className="break-all">{path && show(value)}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="rounded-lg border p-4">
          <h2 className="mb-2 text-xs text-muted-foreground">Expected</h2>
          <dl className="space-y-2">
            {rules.map(([name, value]) => (
              <div key={name}>
                <dt className="text-xs text-muted-foreground">{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>

      <RunForm item={item} onRun={onRun} />

      <Section title="Run history">
        {item.runs.length === 0 ? (
          <Empty title="Never run">Run it now to see whether the problem still happens.</Empty>
        ) : (
          <ol className="space-y-3">
            {item.runs.map((run, index) => (
              <RunResult key={run.id} run={run} item={item} open={index === 0} />
            ))}
          </ol>
        )}
      </Section>
    </>
  );
}

function RunForm({ item, onRun }: { item: CaseDetail; onRun: () => void }) {
  const [changes, setChanges] = useState<Changes>(NO_CHANGES);
  const [execution, setExecution] = useState("");
  const [busy, setBusy] = useState<"run" | "check">();
  const [error, setError] = useState<string>();
  const recent = useApi<Page<ExecutionSummary>>(
    `/executions${query({ project_id: item.project_id, data_source: item.data_source, limit: 25 })}`,
  );

  async function send(kind: "run" | "check", body: unknown) {
    setBusy(kind);
    setError(undefined);
    try {
      await post(`/reproduction-cases/${item.id}/${kind}`, body);
      onRun();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <div className="mb-8 rounded-lg border bg-card p-4">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          send("run", { overrides: toOverrides(changes, item.search_parameters) });
        }}
      >
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={!!busy}>
            {busy === "run"
              ? "Searching…"
              : countChanges(changes)
                ? "Run with changes"
                : "Run again"}
          </Button>
          <span className="text-muted-foreground">
            {item.data_source === "live"
              ? "Searches Exa now and uses credits on your account."
              : "Searches the built-in mock web. No credits are used."}
          </span>
        </div>
        <details className="mt-4">
          <summary className="cursor-pointer text-muted-foreground">
            Try a fix without changing the case
          </summary>
          <div className="mt-4">
            <RequestEditor
              value={changes}
              onChange={setChanges}
              query={item.query}
              parameters={item.search_parameters}
              pinned={!!item.snapshot_as_of}
            />
          </div>
        </details>
      </form>
      <details className="mt-3">
        <summary className="cursor-pointer text-muted-foreground">
          Check a run of your agent instead
        </summary>
        <form
          className="mt-4 flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            send("check", { execution_id: execution });
          }}
        >
          <div className="min-w-0 flex-1 space-y-1.5">
            <Label htmlFor="check-execution">Captured execution</Label>
            <NativeSelect
              id="check-execution"
              className="w-full"
              required
              value={execution}
              onChange={(event) => setExecution(event.target.value)}
            >
              <NativeSelectOption value="">Choose a recent execution</NativeSelectOption>
              {recent.data?.items.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {`${dateTime(row.started_at)}: ${row.task_name}, ${row.query}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          <Button type="submit" variant="outline" disabled={!!busy}>
            {busy === "check" ? "Checking…" : "Check it"}
          </Button>
        </form>
      </details>
      <div className="mt-3 empty:hidden">
        <ErrorText>{error}</ErrorText>
      </div>
    </div>
  );
}

function RunResult({ run, item, open }: { run: CaseRun; item: CaseDetail; open: boolean }) {
  const { result } = run;
  const changes = [
    ...(run.overrides.query ? [["query", run.overrides.query] as const] : []),
    ...flatten(run.overrides.parameters ?? {}).filter(([path]) => path),
  ];
  return (
    <li>
      <details open={open} className="rounded-lg border">
        <summary className="flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3">
          <Status value={run.status} />
          <span>{result.summary}</span>
          <span className="ml-auto text-xs text-muted-foreground">{dateTime(run.created_at)}</span>
        </summary>
        <div className="space-y-4 border-t px-4 py-3">
          {changes.length > 0 && (
            <p className="font-mono text-xs text-changed">
              Changed: {changes.map(([path, value]) => `${path} = ${show(value)}`).join("; ")}
            </p>
          )}
          <ul className="space-y-2">
            {result.checks?.map((check) => (
              <li key={check.name}>
                <p className="flex flex-wrap gap-x-3">
                  {check.status === "skipped" ? (
                    <span className="text-muted-foreground">Skipped</span>
                  ) : (
                    <Status value={check.status} />
                  )}
                  {check.message}
                </p>
                {!!check.details?.length && (
                  <ul className="mt-1 list-disc pl-9 text-xs break-all text-muted-foreground">
                    {check.details.map((text) => (
                      <li key={text}>{text}</li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
          {result.metrics && (
            <p className="text-xs text-muted-foreground">
              Against the {plural(result.metrics.labelled, "expected source")}, top{" "}
              {result.metrics.k}: recall {percent(result.metrics.recall_at_k)}, precision{" "}
              {percent(result.metrics.precision_at_k)} or more, reciprocal rank{" "}
              {result.metrics.reciprocal_rank.toFixed(2)}
            </p>
          )}
          {result.snapshot && (
            <div className="rounded-md border border-changed/40 p-3">
              <p className="font-medium">Content as of {result.snapshot.as_of}</p>
              <p className="mt-1 max-w-prose text-muted-foreground">{result.snapshot.note}</p>
              <ul className="mt-2 space-y-1">
                {result.snapshot.pages?.map((page) => (
                  <li key={page.url}>
                    <Url url={page.url} />
                    <span className="block text-xs text-muted-foreground">
                      {page.status === "available"
                        ? `Historical content available${page.version_date ? `, stored ${page.version_date.slice(0, 10)}` : ""}`
                        : page.reason}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="flex gap-4">
            <Link href={`/executions/${run.execution_id}`} className="text-brand hover:underline">
              View execution
            </Link>
            {item.baseline_execution_id && (
              <Link
                href={`/compare${query({ baseline: item.baseline_execution_id, other: run.execution_id })}`}
                className="text-brand hover:underline"
              >
                Compare with the baseline
              </Link>
            )}
          </p>
        </div>
      </details>
    </li>
  );
}

const percent = (value: number | null | undefined) =>
  value == null ? "–" : `${Math.round(value * 100)}%`;
