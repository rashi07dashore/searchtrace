"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorText } from "@/components/common";
import { lines } from "@/components/request-editor";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { type CaseDetail, type InvestigationDetail, post } from "@/lib/api";

const number = (text: string) => (text ? Number(text) : null);

/** Turn an investigation into a saved test. */
export function CaseForm({ investigation }: { investigation: InvestigationDetail }) {
  const router = useRouter();
  const dropped = investigation.report.comparison.sources
    .filter((item) => item.presence === "dropped")
    .map((item) => item.canonical_url);
  const [form, setForm] = useState({
    name: `${investigation.task_name} regression`,
    request_from: "failed",
    expected_urls: dropped.join("\n"),
    min_expected_sources: "",
    top_k: "",
    expected_domains: "",
    excluded_domains: "",
    required_citations: "",
    min_results: "",
    max_results: "",
    snapshot_as_of: "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();

  const bind = (name: keyof typeof form) => ({
    id: `case-${name}`,
    value: form[name],
    onChange: (event: { target: { value: string } }) =>
      setForm({ ...form, [name]: event.target.value }),
  });
  const field = (
    name: keyof typeof form,
    label: string,
    input: React.ComponentProps<"input"> = {},
  ) => (
    <div className="space-y-1.5">
      <Label htmlFor={`case-${name}`}>{label}</Label>
      <Input {...input} {...bind(name)} />
    </div>
  );
  const count = { type: "number", min: 1, max: 100 };

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(undefined);
    try {
      const created = await post<CaseDetail>("/reproduction-cases", {
        name: form.name,
        failure_report_id: investigation.id,
        request_from: form.request_from,
        expected_urls: lines(form.expected_urls),
        expected_domains: lines(form.expected_domains),
        excluded_domains: lines(form.excluded_domains),
        required_citations: lines(form.required_citations),
        thresholds: {
          top_k: number(form.top_k),
          min_expected_sources: number(form.min_expected_sources),
          min_results: number(form.min_results),
          max_results: number(form.max_results),
        },
        snapshot_as_of: form.snapshot_as_of || null,
      });
      router.push(`/reproduction-cases/${created.id}`);
    } catch (cause) {
      setError((cause as Error).message);
      setSaving(false);
    }
  }

  return (
    <form
      id="case"
      onSubmit={save}
      className="mb-8 scroll-mt-4 rounded-lg border bg-card p-4"
      aria-labelledby="case-title"
    >
      <h2 id="case-title" className="font-medium">
        Convert to a regression test
      </h2>
      <p className="mt-1 mb-4 max-w-prose text-muted-foreground">
        Saves the request with what you expect from it, so you can run it again after a fix. Keep
        only the sources that really matter.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        {field("name", "Name", { required: true, maxLength: 200 })}
        <div className="space-y-1.5">
          <Label htmlFor="case-request_from">Request to repeat</Label>
          <NativeSelect className="w-full" {...bind("request_from")}>
            <NativeSelectOption value="failed">The failed run</NativeSelectOption>
            <NativeSelectOption value="baseline">The baseline</NativeSelectOption>
          </NativeSelect>
        </div>
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="case-expected_urls">Expected sources, one URL per line</Label>
          <Textarea className="font-mono text-xs" {...bind("expected_urls")} />
          {dropped.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Filled in with the sources this run dropped.
            </p>
          )}
        </div>
        {field("min_expected_sources", "How many of them are needed", {
          ...count,
          placeholder: "All",
        })}
        {field("top_k", "Must be in the top", { ...count, placeholder: "Any rank" })}
        {field("expected_domains", "Expected domains", { placeholder: "docs.example.com" })}
        {field("excluded_domains", "Domains that must not appear")}
      </div>
      <details className="mt-4">
        <summary className="cursor-pointer text-muted-foreground">
          Result count, citations and content cutoff
        </summary>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {field("min_results", "Fewest results", { ...count, min: 0 })}
          {field("max_results", "Most results", { ...count, min: 0 })}
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="case-required_citations">Required citations, one URL per line</Label>
            <Textarea className="font-mono text-xs" {...bind("required_citations")} />
            <p className="text-xs text-muted-foreground">
              Checked only on runs of your agent, because a repeated search has no answer.
            </p>
          </div>
          <div className="space-y-1.5">
            {field("snapshot_as_of", "Content cutoff (Exa Snapshot)", { type: "date" })}
          </div>
          <p className="self-end text-xs text-muted-foreground">
            Pins page content to this date. Ranking is not pinned, so sources and their order may
            differ from that day. Your Exa plan must include Snapshot.
          </p>
        </div>
      </details>
      <div className="mt-4 flex items-center gap-3">
        <Button type="submit" disabled={saving}>
          {saving ? "Saving…" : "Save regression test"}
        </Button>
        <ErrorText>{error}</ErrorText>
      </div>
    </form>
  );
}
