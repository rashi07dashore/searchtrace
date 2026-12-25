"use client";

import { ArrowLeftRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ComparisonView } from "@/components/comparison-view";
import { Async, DataSource, Empty, ErrorText, PageHeader } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import {
  type ComparisonResult,
  type ExecutionSummary,
  type FailureType,
  type InvestigationDetail,
  type Loaded,
  post,
  query,
} from "@/lib/api";
import { dateTime, FAILURE_TYPES } from "@/lib/format";

function useComparison(baseline: string, other: string): Loaded<ComparisonResult> {
  const [state, setState] = useState<{ key: string; data?: ComparisonResult; error?: string }>({
    key: "",
  });
  const [attempt, setAttempt] = useState(0);
  const key = `${baseline}/${other}/${attempt}`;
  useEffect(() => {
    let current = true;
    post<ComparisonResult>("/executions/compare", {
      baseline_execution_id: baseline,
      candidate_execution_id: other,
    }).then(
      (data) => current && setState({ key, data }),
      (error: Error) => current && setState({ key, error: error.message }),
    );
    return () => {
      current = false;
    };
  }, [baseline, other, key]);
  const loading = state.key !== key;
  return {
    data: loading ? undefined : state.data,
    error: loading ? undefined : state.error,
    loading,
    reload: () => setAttempt((value) => value + 1),
  };
}

export function ComparePage({ baseline, other }: { baseline: string; other: string }) {
  if (!baseline || !other) {
    return (
      <>
        <PageHeader title="Compare executions" />
        <Empty title="Choose two executions first">
          <Link href="/executions" className="text-brand hover:underline">
            Go to executions
          </Link>
        </Empty>
      </>
    );
  }
  return <Pair baseline={baseline} other={other} />;
}

function Pair({ baseline, other }: { baseline: string; other: string }) {
  const router = useRouter();
  const state = useComparison(baseline, other);
  return (
    <>
      <PageHeader
        title="Compare executions"
        back={{ href: "/executions", label: "Executions" }}
      >
        <Button
          variant="outline"
          size="sm"
          onClick={() => router.replace(`/compare${query({ baseline: other, other: baseline })}`)}
        >
          <ArrowLeftRight aria-hidden /> Swap
        </Button>
      </PageHeader>
      <Async state={state}>
        {(result) => (
          <>
            <div className="mb-6 grid gap-3 sm:grid-cols-2">
              <Run title="Baseline (known good)" run={result.baseline} />
              <Run title="Other run" run={result.candidate} />
            </div>
            <ComparisonView comparison={result.comparison} />
            <InvestigationForm baseline={baseline} failed={other} />
          </>
        )}
      </Async>
    </>
  );
}

export function Run({ title, run }: { title: string; run: ExecutionSummary }) {
  return (
    <div className="rounded-lg border p-4">
      <div className="mb-1 flex items-center justify-between gap-2">
        <h2 className="text-xs text-muted-foreground">{title}</h2>
        <DataSource value={run.data_source} />
      </div>
      <Link href={`/executions/${run.id}`} className="font-medium hover:text-brand hover:underline">
        {run.query}
      </Link>
      <p className="mt-1 text-xs text-muted-foreground">
        {dateTime(run.started_at)}
        {run.application_version && ` · version ${run.application_version}`}
      </p>
    </div>
  );
}

function InvestigationForm({ baseline, failed }: { baseline: string; failed: string }) {
  const router = useRouter();
  const [type, setType] = useState<FailureType>("missing_source");
  const [description, setDescription] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(undefined);
    try {
      const created = await post<InvestigationDetail>("/investigations", {
        baseline_execution_id: baseline,
        failed_execution_id: failed,
        failure_type: type,
        description,
      });
      router.push(`/investigations/${created.id}`);
    } catch (cause) {
      setError((cause as Error).message);
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="rounded-lg border bg-card p-4">
      <h2 className="font-medium">Investigate this difference</h2>
      <p className="mt-1 mb-4 max-w-prose text-muted-foreground">
        Keeps this comparison with possible explanations and next steps. You can turn it into a
        regression test later.
      </p>
      <div className="grid gap-4 sm:grid-cols-[12rem_1fr]">
        <div className="space-y-1.5">
          <Label htmlFor="failure-type">What went wrong</Label>
          <NativeSelect
            id="failure-type"
            className="w-full"
            value={type}
            onChange={(event) => setType(event.target.value as FailureType)}
          >
            {Object.entries(FAILURE_TYPES).map(([value, label]) => (
              <NativeSelectOption key={value} value={value}>
                {label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="description">Description (optional)</Label>
          <Textarea
            id="description"
            maxLength={5000}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </div>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <Button type="submit" disabled={saving}>
          {saving ? "Saving…" : "Create investigation"}
        </Button>
        <ErrorText>{error}</ErrorText>
      </div>
    </form>
  );
}
