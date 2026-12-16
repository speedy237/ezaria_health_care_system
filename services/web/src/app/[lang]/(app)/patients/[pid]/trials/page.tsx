import { CheckCircle2, ExternalLink, Info } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api } from "@/lib/api";
import { fmtDate, safeExternalUrl } from "@/lib/format";
import type { Trials } from "@/lib/types";
import { ApiState } from "@/components/states";
import { saveReview } from "./actions";

export default async function TrialsPage({ params, searchParams }: {
  params: Promise<{ lang: string; pid: string }>; searchParams: Promise<{ saved?: string; error?: string }>;
}) {
  const { lang, pid } = (await params) as { lang: Locale; pid: string };
  const { saved, error } = await searchParams;
  const t = await getDictionary(lang);
  const res = await api<Trials>(`/api/v1/patients/${encodeURIComponent(pid)}/trials`);
  if (!res.ok) return <ApiState failure={res} t={t} retryHref={`/${lang}/patients/${pid}/trials`} />;
  const d = res.data;
  return (
    <div className="grid grid-main">
      <div className="stack">
        <div className="notice" role="note"><Info size={16} strokeWidth={1.5} aria-hidden /><p>{d.safety}</p></div>
        {error ? <div className="state" role="alert"><p>{t.states.errorLead} ({error})</p></div> : null}
        <section className="card" aria-labelledby="trials-title">
          <div className="card-head">
            <h2 id="trials-title" className="section-title">{t.trials.title}</h2>
            <span className="badge badge-experimental">{t.pilot.experimental}</span>
          </div>
          {d.candidates.length === 0 ? <div className="card-body"><p className="empty-line">{t.trials.none}</p></div> : null}
          {d.candidates.map((c) => {
            const shown = c.criteria.slice(0, 3);
            const rest = c.criteria.slice(3);
            return (
              <article key={c.nct_id} id={c.nct_id} className="trial" data-testid="trial">
                <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                  <h3 className="trial-title">{c.title}</h3>
{safeExternalUrl(c.url) ? (
                  <a className="icon-btn" href={safeExternalUrl(c.url) ?? undefined} target="_blank" rel="noreferrer noopener" title={t.trials.open} aria-label={t.trials.open}>
                    <ExternalLink size={16} strokeWidth={1.5} aria-hidden />
                  </a>
                  ) : null}
                </div>
                <div className="trial-meta">
                  <span className="mono">{c.nct_id}</span>
                  <span>{t.trials.status} : {c.overall_status ?? "—"} {t.trials.asOf} {fmtDate(c.status_as_of, lang)}</span>
                  <span>{t.trials.phases} : {c.phases.join(", ") || "—"}</span>
                </div>
                <p style={{ marginTop: 12, fontSize: 14 }}>
                  <span className="secondary">{t.trials.why} : </span>
                  {c.why_listed.map((w, i) => <span key={i}>{w.patient_condition} <span className="muted">({t.trials.shared} : {w.shared_terms.join(", ")})</span>{i < c.why_listed.length - 1 ? "; " : ""}</span>)}
                </p>
                <p style={{ marginTop: 6, fontSize: 14 }}>
                  <span className="secondary">{t.trials.constraints} : </span>
                  {t.trials.sex} {c.published_constraints.sex ?? "—"}, {t.trials.minAge} {c.published_constraints.min_age ?? "—"}, {t.trials.maxAge} {c.published_constraints.max_age ?? "—"}
                </p>
                <ul className="criteria">
                  {shown.map((cr, i) => <li key={i}><span className="sec">{cr.section}</span><span>{cr.text}</span></li>)}
                </ul>
                {rest.length ? (
                  <details className="more">
                    <summary>{t.trials.more(rest.length)}</summary>
                    <ul className="criteria">{rest.map((cr, i) => <li key={i}><span className="sec">{cr.section}</span><span>{cr.text}</span></li>)}</ul>
                  </details>
                ) : null}
                <p className="row" style={{ marginTop: 12 }}>
                  <span className="badge badge-experimental">{t.trials.eligibility} : {t.trials.eligibilityValue}</span>
                </p>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 6 }}>{t.trials.criteriaStatus}</p>
                {saved === c.nct_id ? (
                  <p className="notice notice-ok" role="status" style={{ marginTop: 12 }}><CheckCircle2 size={16} strokeWidth={1.5} aria-hidden />{t.trials.saved}</p>
                ) : null}
                <form action={saveReview} className="review-form" data-testid="review-form">
                  <input type="hidden" name="lang" value={lang} />
                  <input type="hidden" name="pid" value={pid} />
                  <input type="hidden" name="nct" value={c.nct_id} />
                  <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
                    <legend className="label" style={{ marginBottom: 8 }}>{t.trials.review}</legend>
                    <div className="decision-group">
                      {(["to_discuss", "needs_information", "not_relevant"] as const).map((k, i) => (
                        <label key={k}>
                          <input type="radio" name="decision" value={k} required defaultChecked={i === 0} />
                          <span>{t.trials.decisions[k]}</span>
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  <label className="field">
                    <span className="label">{t.trials.note}</span>
                    <textarea className="textarea" name="note" maxLength={2000} rows={2} />
                  </label>
                  <div><button className="btn btn-sm" type="submit">{t.trials.save}</button></div>
                </form>
              </article>
            );
          })}
        </section>
      </div>
      <div className="stack">
        <section className="card card-pad" aria-labelledby="method-title">
          <h2 id="method-title" className="section-title" style={{ marginBottom: 8 }}>{t.trials.method}</h2>
          <p className="secondary" style={{ fontSize: 14 }}>{d.method}</p>
        </section>
        <section className="card" aria-labelledby="rev-title">
          <div className="card-head"><h2 id="rev-title" className="section-title">{t.trials.history}</h2><span className="section-note">{d.reviews.length}</span></div>
          <div className="card-body">
            {d.reviews.length === 0 ? <p className="empty-line">{t.trials.noReviews}</p> : (
              <ul className="list" data-testid="reviews">
                {d.reviews.map((r) => (
                  <li key={r.id} className="item">
                    <div className="item-main">
                      <div className="row"><span className="badge">{t.trials.decisions[r.decision]}</span><span className="mono muted">{r.nct_id}</span></div>
                      {r.note ? <p style={{ fontSize: 14, marginTop: 6 }}>{r.note}</p> : null}
                      <p className="muted" style={{ fontSize: 12.5, marginTop: 4 }}>{r.reviewer} · {fmtDate(r.created_at, lang, true)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
