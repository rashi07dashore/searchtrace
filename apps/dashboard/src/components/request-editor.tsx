"use client";

import { useId } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { show } from "@/lib/format";
import type { Overrides } from "@/lib/api";

type Parameters = Record<string, unknown>;

/** Text typed into the form. Empty means "leave this setting as it is". */
export interface Changes {
  query: string;
  type: string;
  num_results: string;
  include_domains: string;
  exclude_domains: string;
  start_published_date: string;
  max_age_hours: string;
}

export const NO_CHANGES: Changes = {
  query: "",
  type: "",
  num_results: "",
  include_domains: "",
  exclude_domains: "",
  start_published_date: "",
  max_age_hours: "",
};

const TYPES = ["auto", "fast", "instant", "lite", "deep"];

export const lines = (text: string) => text.split(/[\s,]+/).filter(Boolean);

/** Only the settings that were filled in. */
export function toOverrides(changes: Changes, base: Parameters): Overrides {
  const parameters: Parameters = {};
  if (changes.type) parameters.type = changes.type;
  if (changes.num_results) parameters.num_results = Number(changes.num_results);
  if (changes.include_domains.trim()) parameters.include_domains = lines(changes.include_domains);
  if (changes.exclude_domains.trim()) parameters.exclude_domains = lines(changes.exclude_domains);
  if (changes.start_published_date) parameters.start_published_date = changes.start_published_date;
  if (changes.max_age_hours) {
    // Nested settings are replaced as a whole, so keep the others.
    const contents = (base.contents || {}) as Parameters;
    parameters.contents = { ...contents, max_age_hours: Number(changes.max_age_hours) };
  }
  return { query: changes.query.trim() || null, parameters };
}

export const countChanges = (changes: Changes) =>
  Object.values(changes).filter((value) => value.trim()).length;

export function RequestEditor(props: {
  value: Changes;
  onChange: (value: Changes) => void;
  query: string;
  parameters: Parameters;
  /** Exa does not allow a freshness limit together with a content cutoff. */
  pinned?: boolean;
}) {
  const { value, onChange, parameters } = props;
  const id = useId();
  const contents = (parameters.contents || {}) as Parameters;
  const now = (current: unknown) => `Now: ${show(current)}`;
  const field = (name: keyof Changes, label: string, input: React.ComponentProps<"input">) => (
    <div className="space-y-1.5">
      <Label htmlFor={`${id}-${name}`}>{label}</Label>
      <Input
        id={`${id}-${name}`}
        value={value[name]}
        onChange={(event) => onChange({ ...value, [name]: event.target.value })}
        {...input}
      />
    </div>
  );
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2">
        {field("query", "Query", { placeholder: props.query, maxLength: 5000 })}
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-type`}>Search type</Label>
        <NativeSelect
          id={`${id}-type`}
          className="w-full"
          value={value.type}
          onChange={(event) => onChange({ ...value, type: event.target.value })}
        >
          <NativeSelectOption value="">{now(parameters.type ?? "auto")}</NativeSelectOption>
          {TYPES.map((type) => (
            <NativeSelectOption key={type} value={type}>
              {type}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      {field("num_results", "Number of results", {
        type: "number",
        min: 1,
        max: 100,
        placeholder: now(parameters.num_results ?? 10),
      })}
      {field("include_domains", "Only these domains", {
        placeholder: now(parameters.include_domains),
      })}
      {field("exclude_domains", "Exclude domains", {
        placeholder: now(parameters.exclude_domains),
      })}
      {field("start_published_date", "Published after", { type: "date" })}
      {!props.pinned &&
        field("max_age_hours", "Maximum content age (hours)", {
          type: "number",
          min: 0,
          placeholder: now(contents.max_age_hours),
        })}
    </div>
  );
}
