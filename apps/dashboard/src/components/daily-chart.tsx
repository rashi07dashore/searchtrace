"use client";

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Overview } from "@/lib/api";

const SERIES = [
  { key: "success", name: "Success", color: "var(--added)" },
  { key: "partial", name: "Partial", color: "var(--changed)" },
  { key: "error", name: "Error", color: "var(--dropped)" },
];

const day = (value: string) =>
  new Date(`${value}T00:00:00Z`).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });

export function DailyChart({ days }: { days: Overview["daily"] }) {
  const total = days.reduce((sum, d) => sum + d.success! + d.partial! + d.error!, 0);
  return (
    <figure
      className="rounded-lg border bg-card p-4"
      aria-label={`Executions per day over the last ${days.length} days, ${total} in total`}
    >
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={days} margin={{ top: 4, right: 4, bottom: 0, left: -20 }} barCategoryGap="25%">
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis
            dataKey="date"
            tickFormatter={day}
            tickLine={false}
            axisLine={false}
            minTickGap={24}
            tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
          />
          <Tooltip
            cursor={{ fill: "var(--muted)" }}
            labelFormatter={(value) => day(String(value))}
            contentStyle={{
              background: "var(--popover)",
              border: "1px solid var(--border)",
              borderRadius: 6,
              fontSize: 12,
            }}
          />
          <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
          {SERIES.map((item) => (
            <Bar
              key={item.key}
              dataKey={item.key}
              name={item.name}
              fill={item.color}
              stackId="status"
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}
