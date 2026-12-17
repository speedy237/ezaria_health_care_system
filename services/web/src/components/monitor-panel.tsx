"use client";
import { useEffect, useRef, useState } from "react";
import { CirclePlay, CircleStop, RotateCcw, ShieldAlert } from "lucide-react";

type Vital = "heart_rate" | "spo2" | "resp_rate" | "systolic_bp";
const VITALS: Vital[] = ["heart_rate", "spo2", "resp_rate", "systolic_bp"];
/** Echelles fixes : la courbe se remplit sans que l'axe ne saute. Seuils = regles de l'API. */
const SCALE: Record<Vital, { min: number; max: number; threshold?: number }> = {
  heart_rate: { min: 40, max: 160, threshold: 120 },
  spo2: { min: 80, max: 100, threshold: 90 },
  resp_rate: { min: 6, max: 36, threshold: 24 },
  systolic_bp: { min: 80, max: 170 },
};
const RULE_VITAL: Record<string, Vital> = { spo2_low: "spo2", heart_rate_high: "heart_rate", resp_rate_high: "resp_rate" };
const SPAN = 1800;
const SPEEDS = { slow: 500, normal: 250, fast: 100 } as const;

interface Sample { t: number; heart_rate: number; spo2: number; resp_rate: number; systolic_bp: number }
interface MonEvent { rule: string; state: "start" | "end"; t: number; value: number; threshold: number; detect_us: number }

export interface MonitorLabels {
  start: string; stop: string; restart: string; speed: string; speeds: Record<string, string>; elapsed: string;
  vitals: Record<string, string>; units: Record<string, string>; events: string; noEvents: string;
  rules: Record<string, string>; started: string; ended: string; simulated: string; at: string; detection: string;
  error: string; threshold: string;
}

function mmss(t: number) {
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
}

function Trace({ vital, samples, events, label }: { vital: Vital; samples: Sample[]; events: MonEvent[]; label: string }) {
  const W = 320, H = 96, P = 4;
  const { min, max, threshold } = SCALE[vital];
  const x = (t: number) => P + (t / SPAN) * (W - 2 * P);
  const y = (v: number) => P + (1 - (Math.min(max, Math.max(min, v)) - min) / (max - min)) * (H - 2 * P);
  const d = samples.map((s, i) => `${i ? "L" : "M"}${x(s.t).toFixed(1)},${y(s[vital]).toFixed(1)}`).join(" ");
  // Bandes des episodes : de l'evenement « start » a son « end » (ou au dernier point recu).
  const bands: { a: number; b: number }[] = [];
  let open: number | null = null;
  for (const e of events.filter((e) => RULE_VITAL[e.rule] === vital)) {
    if (e.state === "start") open = e.t;
    else if (open !== null) { bands.push({ a: open, b: e.t }); open = null; }
  }
  if (open !== null) bands.push({ a: open, b: samples.at(-1)?.t ?? open });
  const last = samples.at(-1);
  return (
    <svg className="trace" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} preserveAspectRatio="none">
      {bands.map((b, i) => <rect key={i} className="trace-band" x={x(b.a)} y={0} width={Math.max(2, x(b.b) - x(b.a))} height={H} />)}
      {threshold !== undefined ? <line className="trace-threshold" x1={P} x2={W - P} y1={y(threshold)} y2={y(threshold)} /> : null}
      {d ? <path className="trace-line" d={d} vectorEffect="non-scaling-stroke" /> : null}
      {last ? <circle className="trace-head" cx={x(last.t)} cy={y(last[vital])} r={3} /> : null}
    </svg>
  );
}

export function MonitorPanel({ pid, labels }: { pid: string; labels: MonitorLabels }) {
  const [samples, setSamples] = useState<Sample[]>([]);
  const [events, setEvents] = useState<MonEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [failed, setFailed] = useState(false);
  const [speed, setSpeed] = useState<keyof typeof SPEEDS>("normal");
  const src = useRef<EventSource | null>(null);

  function stop() {
    src.current?.close();
    src.current = null;
    setRunning(false);
  }

  function start() {
    stop();
    setSamples([]); setEvents([]); setFailed(false); setRunning(true);
    const es = new EventSource(`/api/patients/${encodeURIComponent(pid)}/monitoring?interval_ms=${SPEEDS[speed]}`);
    src.current = es;
    es.addEventListener("sample", (m) => setSamples((s) => [...s, JSON.parse((m as MessageEvent).data)]));
    es.addEventListener("event", (m) => setEvents((s) => [...s, JSON.parse((m as MessageEvent).data)]));
    es.addEventListener("end", () => { es.close(); src.current = null; setRunning(false); });
    es.onerror = () => { if (src.current === es) { es.close(); src.current = null; setRunning(false); setFailed(true); } };
  }

  useEffect(() => () => src.current?.close(), []);
  const last = samples.at(-1);
  const done = !running && samples.length > 0;

  return (
    <div className="stack" data-testid="monitor">
      <div className="card card-pad monitor-bar">
        <div className="row" style={{ gap: 8 }}>
          {running ? (
            <button type="button" className="btn btn-quiet" onClick={stop} data-testid="monitor-stop">
              <CircleStop size={16} strokeWidth={1.5} aria-hidden />{labels.stop}
            </button>
          ) : (
            <button type="button" className="btn" onClick={start} data-testid="monitor-start">
              {done ? <RotateCcw size={16} strokeWidth={1.5} aria-hidden /> : <CirclePlay size={16} strokeWidth={1.5} aria-hidden />}
              {done ? labels.restart : labels.start}
            </button>
          )}
          <span className="segmented" role="group" aria-label={labels.speed}>
            {(Object.keys(SPEEDS) as (keyof typeof SPEEDS)[]).map((k) => (
              <button key={k} type="button" aria-pressed={speed === k} disabled={running} onClick={() => setSpeed(k)}>{labels.speeds[k]}</button>
            ))}
          </span>
        </div>
        <div className="monitor-clock">
          <span className="label">{labels.elapsed}</span>
          <span className="mono" data-testid="monitor-clock">{mmss(last?.t ?? 0)} / {mmss(SPAN)}</span>
        </div>
      </div>
      {failed ? <p className="notice" role="alert"><ShieldAlert size={16} strokeWidth={1.5} aria-hidden />{labels.error}</p> : null}

      <div className="monitor-grid">
        <div className="card vitals" aria-live="off">
          {VITALS.map((v) => {
            const hot = events.some((e) => RULE_VITAL[e.rule] === v) &&
              (() => { const evs = events.filter((e) => RULE_VITAL[e.rule] === v); return evs.at(-1)?.state === "start"; })();
            return (
              <div key={v} className="vital" data-hot={hot ? "true" : undefined} data-testid={`vital-${v}`}>
                <div className="vital-head">
                  <span className="vital-name">{labels.vitals[v]}</span>
                  <span className="vital-value">
                    <b>{last ? last[v].toFixed(v === "spo2" ? 1 : 0) : "--"}</b>
                    <span className="unit">{labels.units[v]}</span>
                  </span>
                </div>
                <Trace vital={v} samples={samples} events={events} label={labels.vitals[v]} />
                {SCALE[v].threshold !== undefined ? (
                  <span className="vital-foot">{labels.threshold} {SCALE[v].threshold}{labels.units[v].replace("/min", "")}</span>
                ) : <span className="vital-foot">&nbsp;</span>}
              </div>
            );
          })}
        </div>
        <section className="card">
          <header className="card-head">
            <h2 className="section-title">{labels.events}</h2>
            <span className="badge badge-experimental">{labels.simulated}</span>
          </header>
          <div className="card-body">
            {events.length === 0 ? <p className="section-note">{labels.noEvents}</p> : (
              <ol className="list" data-testid="monitor-events" aria-live="polite">
                {events.map((e, i) => (
                  <li key={i} className="item">
                    <span className="item-main">
                      <span className="item-title">{labels.rules[e.rule] ?? e.rule}</span>
                      <span className="secondary" style={{ display: "block", fontSize: 13 }}>
                        {e.state === "start" ? labels.started : labels.ended} {labels.at} {mmss(e.t)}, {e.value}
                      </span>
                    </span>
                    <span className="item-meta mono" title={labels.detection}>{e.detect_us} µs</span>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
