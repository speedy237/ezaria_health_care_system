import type { TimelineEvent } from "@/lib/types";

/** Chronologie du dossier : une ligne par type de ressource FHIR, un point par evenement date. */
export const SERIES: Record<string, string> = {
  Encounter: "var(--s-encounter)", Condition: "var(--s-condition)", Procedure: "var(--s-procedure)",
  MedicationRequest: "var(--s-medication)", Observation: "var(--s-observation)", Immunization: "var(--s-immunization)",
  DiagnosticReport: "var(--s-report)", AllergyIntolerance: "var(--s-allergy)", CarePlan: "var(--s-careplan)",
};

export function TimelineRibbon({ events, labels, title }: { events: TimelineEvent[]; labels: Record<string, string>; title: string }) {
  const dated = events.filter((e) => e.date).map((e) => ({ ...e, t: new Date(e.date!).getTime() })).filter((e) => !Number.isNaN(e.t));
  if (dated.length === 0) return null;
  const counts = new Map<string, number>();
  dated.forEach((e) => counts.set(e.type, (counts.get(e.type) ?? 0) + 1));
  const lanes = [...counts.keys()].sort((a, b) => Object.keys(SERIES).indexOf(a) - Object.keys(SERIES).indexOf(b));
  const W = 1000, left = 132, right = 16, laneH = 28, top = 8, axisH = 28;
  const H = top + lanes.length * laneH + axisH;
  const min = Math.min(...dated.map((e) => e.t)), max = Math.max(...dated.map((e) => e.t));
  const span = Math.max(max - min, 86400000);
  const x = (t: number) => left + ((t - min) / span) * (W - left - right);
  const y0 = new Date(min).getUTCFullYear(), y1 = new Date(max).getUTCFullYear();
  const step = Math.max(1, Math.ceil((y1 - y0 + 1) / 8));
  const years: number[] = [];
  for (let y = y0 + 1; y <= y1; y += step) years.push(y);
  return (
    <svg className="ribbon" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} data-testid="timeline-ribbon">
      {lanes.map((lane, i) => {
        const cy = top + i * laneH + laneH / 2;
        return (
          <g key={lane}>
            <line className="lane" x1={left} x2={W - right} y1={cy} y2={cy} />
            <text className="lane-label" x={0} y={cy + 4}>{labels[lane] ?? lane} <tspan className="tick">{counts.get(lane)}</tspan></text>
            {dated.filter((e) => e.type === lane).map((e, j) => (
              <circle key={j} cx={x(e.t)} cy={cy} r={4} fill={SERIES[lane] ?? "var(--text-3)"} fillOpacity={0.55}>
                <title>{`${e.date?.slice(0, 10)} · ${e.concept.text ?? e.type}`}</title>
              </circle>
            ))}
          </g>
        );
      })}
      <line className="axis" x1={left} x2={W - right} y1={H - axisH + 4} y2={H - axisH + 4} />
      {years.map((y) => {
        const xx = x(Date.UTC(y, 0, 1));
        return (
          <g key={y}>
            <line className="axis" x1={xx} x2={xx} y1={H - axisH + 4} y2={H - axisH + 8} />
            <text className="tick" x={xx} y={H - 6} textAnchor="middle">{y}</text>
          </g>
        );
      })}
    </svg>
  );
}
