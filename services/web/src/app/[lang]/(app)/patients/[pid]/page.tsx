import Link from "next/link";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api } from "@/lib/api";
import { fmtDate, fmtNum } from "@/lib/format";
import type { Item, Summary, Timeline } from "@/lib/types";
import { ApiState } from "@/components/states";
import { Provenance } from "@/components/provenance";
import { SERIES, TimelineRibbon } from "@/components/timeline-ribbon";

function ItemList({ items, lang, none }: { items: Item[]; lang: Locale; none: string }) {
  if (items.length === 0) return <p className="empty-line">{none}</p>;
  return (
    <ul className="list">
      {items.map((it, i) => (
        <li key={i} className="item">
          <div className="item-main">
            <div>{it.concept.text ?? it.concept.code}</div>
            <div className="prov-row"><Provenance p={it.provenance} lang={lang} compact /></div>
          </div>
          <span className="item-meta mono">{fmtDate(it.date, lang)}</span>
        </li>
      ))}
    </ul>
  );
}

export default async function RecordSummary({ params }: { params: Promise<{ lang: string; pid: string }> }) {
  const { lang, pid } = (await params) as { lang: Locale; pid: string };
  const t = await getDictionary(lang);
  const id = encodeURIComponent(pid);
  const [summary, timeline] = await Promise.all([
    api<Summary>(`/api/v1/patients/${id}/summary`),
    api<Timeline>(`/api/v1/patients/${id}/timeline?limit=2000`),
  ]);
  if (!summary.ok) return <ApiState failure={summary} t={t} retryHref={`/${lang}/patients/${pid}`} />;
  const s = summary.data;
  const recent = timeline.ok ? timeline.data.events.slice(0, 12) : [];
  return (
    <div className="stack">
      <section className="card" aria-labelledby="tl-title">
        <div className="card-head">
          <h2 id="tl-title" className="section-title">{t.record.timeline}</h2>
          {timeline.ok ? <span className="section-note">{t.record.timelineLead(timeline.data.returned, timeline.data.total, timeline.data.undated)}</span> : null}
        </div>
        <div className="card-body">
          {timeline.ok
            ? <div className="ribbon-wrap"><TimelineRibbon events={timeline.data.events} labels={t.record.timelineTypes} title={t.record.timeline} /></div>
            : <ApiState failure={timeline} t={t} />}
        </div>
      </section>

      <div className="grid grid-main">
        <div className="stack">
          <section className="card" aria-labelledby="sum-title">
            <div className="card-head">
              <h2 id="sum-title" className="section-title">{t.record.summaryTitle}</h2>
              <span className="section-note">{t.record.generatedBy} <span className="mono">{s.generated_by}</span></span>
            </div>
            <div className="card-body stack" style={{ gap: 24 }}>
              <div>
                <h3 className="label">{t.record.conditions}</h3>
                <ItemList items={s.active_conditions} lang={lang} none={t.record.none} />
              </div>
              <div>
                <h3 className="label">{t.record.medications}</h3>
                <ItemList items={s.active_medications} lang={lang} none={t.record.none} />
              </div>
              <div>
                <h3 className="label">{t.record.allergies}</h3>
                <ItemList items={s.active_allergies} lang={lang} none={t.record.none} />
              </div>
              <p className="notice" role="note">{s.safety}</p>
            </div>
          </section>
        </div>

        <div className="stack">
          <section className="card" aria-labelledby="lab-title">
            <div className="card-head">
              <h2 id="lab-title" className="section-title">{t.record.latestLabs}</h2>
              <Link className="inline-link" href={`/${lang}/patients/${pid}/labs`}>{t.labs.title}</Link>
            </div>
            <div className="card-body">
              {s.latest_labs.length === 0 ? <p className="empty-line">{t.record.none}</p> : (
                <ul className="list">
                  {s.latest_labs.slice(0, 8).map((o, i) => (
                    <li key={i} className="item">
                      <div className="item-main">
                        <div style={{ fontSize: 14 }}>{o.concept.text}</div>
                        <div className="prov-row"><Provenance p={o.provenance} lang={lang} compact /></div>
                      </div>
                      <div style={{ textAlign: "right" }}>
                        <div className="value">{o.value ? fmtNum(o.value.value, lang) : o.value_text ?? "—"}<span className="unit">{o.value?.unit}</span></div>
                        <div className="item-meta mono">{fmtDate(o.date, lang)}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="card" aria-labelledby="ev-title">
            <div className="card-head"><h2 id="ev-title" className="section-title">{t.record.recentEvents}</h2></div>
            <div className="card-body">
              {s.last_encounter ? (
                <p className="secondary" style={{ fontSize: 14, marginBottom: 8 }}>
                  {t.record.lastEncounter} : {s.last_encounter.type.text ?? "—"}, {fmtDate(s.last_encounter.date, lang)}
                </p>
              ) : null}
              <ul>
                {recent.map((e, i) => (
                  <li key={i} className="event">
                    <span className="event-date">{e.date ? e.date.slice(0, 10) : "—"}</span>
                    <span className="dot" style={{ color: SERIES[e.type] ?? "var(--text-3)" }} aria-hidden />
                    <span>
                      <span className="event-title">{e.concept.text ?? e.type}</span>
                      <span className="muted" style={{ fontSize: 12.5, display: "block" }}>{t.record.timelineTypes[e.type] ?? e.type}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          {s.missing_or_unknown.length ? (
            <section className="card card-pad" aria-labelledby="miss-title">
              <h2 id="miss-title" className="section-title" style={{ marginBottom: 8 }}>{t.record.missing}</h2>
              <ul className="list" data-testid="missing">
                {s.missing_or_unknown.map((m, i) => <li key={i} className="item secondary" style={{ fontSize: 14 }}>{m}</li>)}
              </ul>
            </section>
          ) : null}
        </div>
      </div>
    </div>
  );
}
