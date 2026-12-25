import type { Comparison } from "@/lib/api";

const ROW = 30;
const TOP = 34;
const LEFT = 300;
const RIGHT = 480;
const WIDTH = 780;

const COLORS = {
  same: "var(--muted-foreground)",
  moved: "var(--changed)",
  added: "var(--added)",
  dropped: "var(--dropped)",
};

/** Each source's rank in both runs. Lines join the same page. */
export function RankChart({ sources }: { sources: Comparison["sources"] }) {
  const ranks = sources.flatMap((s) => [s.baseline_rank ?? 0, s.candidate_rank ?? 0]);
  const height = TOP + Math.max(...ranks, 1) * ROW;
  const y = (rank: number) => TOP + (rank - 0.5) * ROW;
  return (
    <figure className="overflow-x-auto rounded-lg border bg-card p-3">
      <svg
        viewBox={`0 0 ${WIDTH} ${height}`}
        className="w-full min-w-160"
        role="img"
        aria-label="Rank of each source in both runs. The table below has the same data."
      >
        <g fontSize="12" fill="var(--muted-foreground)">
          <text x={LEFT - 18} y="16" textAnchor="end">
            Baseline
          </text>
          <text x={RIGHT + 18} y="16">
            Other run
          </text>
        </g>
        {sources.map((source) => {
          const { baseline_rank: before, candidate_rank: after } = source;
          const kind =
            source.presence !== "common" ? source.presence : source.rank_change ? "moved" : "same";
          const color = COLORS[kind];
          const label = shorten(source.canonical_url);
          return (
            <g key={source.canonical_url} fontSize="12">
              <title>{source.canonical_url}</title>
              {before && after && (
                <line x1={LEFT} y1={y(before)} x2={RIGHT} y2={y(after)} stroke={color} strokeWidth="2" />
              )}
              {before && (
                <Point x={LEFT} y={y(before)} rank={before} label={label} color={color} left />
              )}
              {after && <Point x={RIGHT} y={y(after)} rank={after} label={label} color={color} />}
            </g>
          );
        })}
      </svg>
      <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 px-1 text-xs text-muted-foreground">
        {(["same", "moved", "added", "dropped"] as const).map((kind) => (
          <span key={kind} className="inline-flex items-center gap-1.5">
            <span className="size-2 rounded-full" style={{ background: COLORS[kind] }} />
            {{ same: "Same rank", moved: "Moved", added: "Added", dropped: "Dropped" }[kind]}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

function Point(props: {
  x: number;
  y: number;
  rank: number;
  label: string;
  color: string;
  left?: boolean;
}) {
  const side = props.left ? -1 : 1;
  return (
    <>
      <circle cx={props.x} cy={props.y} r="10" fill={props.color} />
      <text
        x={props.x}
        y={props.y + 4}
        textAnchor="middle"
        fontSize="11"
        fontWeight="600"
        fill="var(--background)"
      >
        {props.rank}
      </text>
      <text
        x={props.x + 18 * side}
        y={props.y + 4}
        textAnchor={props.left ? "end" : "start"}
        fill="var(--foreground)"
      >
        {props.label}
      </text>
    </>
  );
}

function shorten(url: string): string {
  const text = url.replace(/^https?:\/\/(www\.)?/i, "");
  return text.length > 38 ? `${text.slice(0, 18)}…${text.slice(-19)}` : text;
}
