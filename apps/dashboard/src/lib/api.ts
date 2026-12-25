"use client";

import { useCallback, useEffect, useState } from "react";
import type { components } from "./schema";

type Schemas = components["schemas"];
export type Project = Schemas["ProjectOut"];
export type SessionSummary = Schemas["SessionOut"];
export type SessionDetail = Schemas["SessionDetail"];
export type ExecutionSummary = Schemas["ExecutionSummary"];
export type ExecutionDetail = Schemas["ExecutionDetail"];
export type ExecutionRecord = ExecutionDetail["record"];
export type Comparison = Schemas["Comparison"];
export type ComparisonResult = Schemas["ComparisonOut"];
export type Evidence = Schemas["Evidence"];
export type InvestigationSummary = Schemas["InvestigationSummary"];
export type InvestigationDetail = Schemas["InvestigationDetail"];
export type FailureType = InvestigationSummary["failure_type"];
export type Overrides = Schemas["Overrides"];
export type CaseSummary = Schemas["CaseOut"];
export type CaseDetail = Schemas["CaseDetail"];
export type CaseRun = Schemas["RunOut"];
export type ExperimentSummary = Schemas["ExperimentOut"];
export type ExperimentDetail = Schemas["ExperimentDetail"];
export type Overview = Schemas["Overview"];
export type ServerInfo = Schemas["ServerInfo"];

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, init);
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(body?.error?.message ?? `The request failed (HTTP ${response.status}).`);
  }
  return body as T;
}

export function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** Build a query string, leaving out empty values. */
export function query(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") search.set(name, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export interface Loaded<T> {
  data: T | undefined;
  error: string | undefined;
  loading: boolean;
  reload: () => void;
}

/** Load ``path``. Older data stays visible while a new page or filter loads. */
export function useApi<T>(path: string): Loaded<T> {
  const [state, setState] = useState<{ key: string; data?: T; error?: string }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  const key = `${path}#${attempt}`;

  useEffect(() => {
    let current = true;
    request<T>(path).then(
      (data) => current && setState({ key, data }),
      (error: Error) => current && setState({ key, error: error.message }),
    );
    return () => {
      current = false;
    };
  }, [path, key]);

  const reload = useCallback(() => setAttempt((value) => value + 1), []);
  const loading = state.key !== key;
  return { data: state.data, error: loading ? undefined : state.error, loading, reload };
}
