"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Async, DataSource, Empty, ErrorText, PageHeader } from "@/components/common";
import {
  type Changes,
  countChanges,
  lines,
  NO_CHANGES,
  RequestEditor,
  toOverrides,
} from "@/components/request-editor";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { type ExecutionDetail, type ExperimentDetail, post, useApi } from "@/lib/api";
import { plural } from "@/lib/format";

const MAX_VARIANTS = 5;

export function NewExperimentPage({ execution }: { execution: string }) {
  return (
    <>
      <PageHeader title="New experiment" back={{ href: "/experiments", label: "Experiments" }} />
      {execution ? (
        <Load execution={execution} />
      ) : (
        <Empty title="Choose an execution first">
          <Link href="/executions" className="text-brand hover:underline">
            Go to executions
          </Link>
        </Empty>
      )}
    </>
  );
}

function Load({ execution }: { execution: string }) {
  const state = useApi<ExecutionDetail>(`/executions/${encodeURIComponent(execution)}`);
  return <Async state={state}>{(detail) => <Form record={detail.record} />}</Async>;
}

interface Variant {
  key: number;
  name: string;
  changes: Changes;
}

function Form({ record }: { record: ExecutionDetail["record"] }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [relevant, setRelevant] = useState("");
  const [variants, setVariants] = useState<Variant[]>([
    { key: 1, name: "Variant 1", changes: NO_CHANGES },
  ]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string>();
  const parameters = record.parameters ?? {};

  const update = (key: number, change: Partial<Variant>) =>
    setVariants(variants.map((item) => (item.key === key ? { ...item, ...change } : item)));

  function add() {
    const key = Math.max(...variants.map((item) => item.key)) + 1;
    setVariants([...variants, { key, name: `Variant ${key}`, changes: NO_CHANGES }]);
  }

  async function run(event: React.FormEvent) {
    event.preventDefault();
    setRunning(true);
    setError(undefined);
    try {
      const created = await post<ExperimentDetail>("/experiments", {
        name,
        execution_id: record.id,
        relevant_urls: lines(relevant),
        variants: variants.map((item) => ({
          name: item.name,
          overrides: toOverrides(item.changes, parameters),
        })),
      });
      router.push(`/experiments/${created.id}`);
    } catch (cause) {
      setError((cause as Error).message);
      setRunning(false);
    }
  }

  return (
    <form onSubmit={run} className="max-w-3xl space-y-6">
      <div className="rounded-lg border p-4">
        <div className="mb-1 flex items-center justify-between gap-2">
          <h2 className="text-xs text-muted-foreground">Control: this request, unchanged</h2>
          <DataSource value={record.data_source} />
        </div>
        <Link href={`/executions/${record.id}`} className="hover:text-brand hover:underline">
          {record.query}
        </Link>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="experiment-name">Name</Label>
        <Input
          id="experiment-name"
          required
          maxLength={200}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </div>
      {variants.map((item) => (
        <fieldset key={item.key} className="space-y-4 rounded-lg border bg-card p-4">
          <legend className="sr-only">{item.name}</legend>
          <div className="flex items-end gap-3">
            <div className="flex-1 space-y-1.5">
              <Label htmlFor={`variant-${item.key}`}>Variant name</Label>
              <Input
                id={`variant-${item.key}`}
                required
                maxLength={200}
                value={item.name}
                onChange={(event) => update(item.key, { name: event.target.value })}
              />
            </div>
            {variants.length > 1 && (
              <Button
                type="button"
                variant="outline"
                aria-label={`Remove ${item.name}`}
                onClick={() => setVariants(variants.filter((other) => other.key !== item.key))}
              >
                Remove
              </Button>
            )}
          </div>
          <RequestEditor
            value={item.changes}
            onChange={(changes) => update(item.key, { changes })}
            query={record.query}
            parameters={parameters}
          />
          <p className="text-xs text-muted-foreground">
            {countChanges(item.changes) === 0 &&
              "No changes: this repeats the control and shows how much results vary anyway."}
          </p>
          {countChanges(item.changes) > 1 && (
            <p role="status" className="text-changed">
              This changes {countChanges(item.changes)} settings, so you cannot tell which one made
              the difference. Change one per variant.
            </p>
          )}
        </fieldset>
      ))}
      <Button
        type="button"
        variant="outline"
        disabled={variants.length === MAX_VARIANTS}
        onClick={add}
      >
        Add variant
      </Button>
      <div className="space-y-1.5">
        <Label htmlFor="relevant">Relevant sources (optional), one URL per line</Label>
        <Textarea
          id="relevant"
          className="font-mono text-xs"
          value={relevant}
          onChange={(event) => setRelevant(event.target.value)}
        />
        <p className="text-xs text-muted-foreground">
          Needed to measure quality. Without them you only see what changed.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={running}>
          {running ? "Searching…" : "Run experiment"}
        </Button>
        <span className="text-muted-foreground">
          {plural(variants.length + 1, "search", "searches")}
          {record.data_source === "live"
            ? " using credits on your Exa account."
            : " on the built-in mock web."}
        </span>
        <ErrorText>{error}</ErrorText>
      </div>
    </form>
  );
}
