import type { LabObservation } from "@/lib/types";

/** Courbe d'historique d'une analyse (valeurs brutes de la source, aucune zone « normale » inventee). */
export function LabCurve({ points, title, lang }: { points: LabObservation[]; title: string; lang: string }) {
  const pts = points
    .filter((o) => o.date && o.value && typeof o.value.value === "number")
    .map((o) => ({ t: new Date(o.date!).getTime(), v: o.value!.value, d: o.date!.slice(0, 10) }))
    .sort((a, b) => a.t - b.t);
  if (pts.length === 0) return null;
  const W = 720, H = 260, L = 52, R = 16, T = 16, B = 32;
  const tMin = pts[0].t, tMax = pts.at(-1)!.t, tSpan = Math.max(tMax - tMin, 86400000);
  let vMin = Math.min(...pts.map((p) => p.v)), vMax = Math.max(...pts.map((p) => p.v));
  const pad = (vMax - vMin || Math.abs(vMax) || 1) * 0.15;
  vMin -= pad; vMax += pad;
  const x = (t: number) => L + ((t - tMin) / tSpan) * (W - L - R);
  const y = (v: number) => T + (1 - (v - vMin) / (vMax - vMin)) * (H - T - B);
  const path = pts.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
  const area = `${path} L${x(pts.at(-1)!.t).toFixed(1)},${H - B} L${x(pts[0].t).toFixed(1)},${H - B} Z`;
  const ticks = Array.from({ length: 4 }, (_, i) => vMin + ((i + 0.5) / 4) * (vMax - vMin));
  const nf = new Intl.NumberFormat(lang === "fr" ? "fr-FR" : "en-GB", { maximumFractionDigits: 1 });
  const years = [...new Set(pts.map((p) => new Date(p.t).getUTCFullYear()))];
  const yearTicks = years.filter((_, i) => i % Math.ceil(years.length / 6) === 0);
  return (
    <svg className="curve" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} data-testid="lab-curve">
      {ticks.map((v, i) => (
        <g key={i}>
          <line className="grid-line" x1={L} x2={W - R} y1={y(v)} y2={y(v)} />
          <text className="tick" x={L - 8} y={y(v) + 4} textAnchor="end">{nf.format(v)}</text>
        </g>
      ))}
      {yearTicks.map((yr) => {
        const xx = Math.max(L, x(Date.UTC(yr, 0, 1)));
        return <text key={yr} className="tick" x={xx} y={H - 10} textAnchor="middle">{yr}</text>;
      })}
      <path className="area" d={area} />
      <path className="line" d={path} />
      {pts.map((p, i) => (
        <circle key={i} className={i === pts.length - 1 ? "pt pt-last" : "pt"} cx={x(p.t)} cy={y(p.v)} r={pts.length > 40 ? 2.5 : 3.5}>
          <title>{`${p.d} : ${nf.format(p.v)}`}</title>
        </circle>
      ))}
    </svg>
  );
}
