import { FlaskConical, ShieldAlert } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api } from "@/lib/api";
import { features } from "@/lib/features";
import { fmtDate } from "@/lib/format";
import { ApiState } from "@/components/states";
import { MonitorPanel } from "@/components/monitor-panel";

interface PatientEvent { id: number; kind: string; source: string; ref: string; created_at: string; summary: { observations: number; outside_reference_range: number } }

export default async function MonitoringPage({ params }: { params: Promise<{ lang: string; pid: string }> }) {
  const { lang, pid } = (await params) as { lang: Locale; pid: string };
  const t = await getDictionary(lang);
  const M = t.monitoring;
  const on = await features();
  if (!on.has("monitoring")) return <p className="notice"><ShieldAlert size={16} strokeWidth={1.5} aria-hidden />{M.disabled}</p>;
  const ev = await api<{ events: PatientEvent[] }>(`/api/v1/patients/${encodeURIComponent(pid)}/events`);
  if (!ev.ok) return <ApiState failure={ev} t={t} retryHref={`/${lang}/patients/${pid}/monitoring`} />;
  const labs = ev.data.events.filter((e) => e.kind === "lab_result_received");
  return (
    <div className="stack">
      <div>
        <h2 className="section-title">{M.title}</h2>
        <p className="secondary" style={{ marginTop: 4 }}>{M.lead}</p>
        <p className="notice" style={{ marginTop: 12 }} data-testid="monitor-notice"><ShieldAlert size={16} strokeWidth={1.5} aria-hidden />{M.notice}</p>
      </div>
      <MonitorPanel pid={pid} labels={{
        start: M.start, stop: M.stop, restart: M.restart, speed: M.speed, speeds: M.speeds, elapsed: M.elapsed,
        vitals: M.vitals, units: M.units, events: M.events, noEvents: M.noEvents, rules: M.rules, started: M.started,
        ended: M.ended, simulated: M.simulated, at: M.at, detection: M.detection, error: M.error, threshold: M.threshold,
      }} />
      {on.has("gateway") ? (
        <section className="card" data-testid="lab-arrivals">
          <header className="card-head">
            <div>
              <h2 className="section-title">{M.labArrivals}</h2>
              <p className="section-note" style={{ marginTop: 2 }}>{M.labArrivalsLead}</p>
            </div>
            <span className="badge badge-synthetic">{t.pilot.synthetic}</span>
          </header>
          <div className="card-body">
            {labs.length === 0 ? <p className="section-note">{M.noLab}</p> : (
              <ul className="list">
                {labs.map((e) => (
                  <li key={e.id} className="item">
                    <span className="item-main row" style={{ gap: 10, flexWrap: "nowrap" }}>
                      <FlaskConical size={16} strokeWidth={1.5} aria-hidden style={{ color: "var(--text-3)", flex: "none" }} />
                      <span>
                        <span className="item-title mono" style={{ fontSize: 13 }}>{e.ref}</span>
                        <span className="secondary" style={{ display: "block", fontSize: 13 }}>{M.labLine(e.summary.observations, e.summary.outside_reference_range)}</span>
                      </span>
                    </span>
                    <span className="item-meta">{fmtDate(e.created_at, lang)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      ) : null}
    </div>
  );
}
