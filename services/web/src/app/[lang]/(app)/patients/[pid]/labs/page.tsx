import Link from "next/link";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api } from "@/lib/api";
import { fmtDate, fmtNum } from "@/lib/format";
import type { Labs } from "@/lib/types";
import { ApiState } from "@/components/states";
import { Provenance } from "@/components/provenance";
import { LabCurve } from "@/components/lab-curve";

export default async function LabsPage({ params, searchParams }: {
  params: Promise<{ lang: string; pid: string }>; searchParams: Promise<{ code?: string }>;
}) {
  const { lang, pid } = (await params) as { lang: Locale; pid: string };
  const { code } = await searchParams;
  const t = await getDictionary(lang);
  const id = encodeURIComponent(pid);
  const [labs, hist] = await Promise.all([
    api<Labs>(`/api/v1/patients/${id}/labs?limit=0`),
    code ? api<Labs>(`/api/v1/patients/${id}/labs?code=${encodeURIComponent(code)}&limit=500`) : Promise.resolve(null),
  ]);
  if (!labs.ok) return <ApiState failure={labs} t={t} retryHref={`/${lang}/patients/${pid}/labs`} />;
  const q = labs.data.quality;
  const key = (s: { concept: { system: string | null; code: string | null } }) => `${s.concept.system}|${s.concept.code}`;
  const selected = code ? labs.data.series.find((s) => key(s) === code) : undefined;
  return (
    <div className="stack">
      <p className="secondary">{t.labs.lead}</p>
      <section className="card" aria-label={t.labs.quality}>
        <div className="quality" data-testid="lab-quality">
          <div><b>{q.observations}</b><span>{t.labs.observations}</span></div>
          <div><b>{q.with_quantity}</b><span>{t.labs.withQuantity}</span></div>
          <div><b>{q.ucum_ok}</b><span>{t.labs.ucum}</span></div>
          <div><b>{q.with_reference_range}</b><span>{t.labs.withRange}</span></div>
        </div>
      </section>

      <section className="card" aria-labelledby="hist-title">
        <div className="card-head">
          <h2 id="hist-title" className="section-title">{selected ? selected.concept.text : t.labs.history}</h2>
          {selected ? <span className="mono muted">{selected.concept.code}</span> : null}
        </div>
        <div className="card-body">
          {!code ? <p className="empty-line">{t.labs.pick}</p>
            : hist && !hist.ok ? <ApiState failure={hist} t={t} />
            : hist && hist.ok ? (
              <>
                <LabCurve points={hist.data.observations} title={selected?.concept.text ?? t.labs.history} lang={lang} />
                <p className="section-note" style={{ marginTop: 8 }}>
                  {t.labs.points(hist.data.observations.filter((o) => o.value).length)} · {selected?.latest.value?.unit ?? ""} · {t.labs.noRange}
                </p>
              </>
            ) : null}
        </div>
      </section>

      <section className="card" aria-labelledby="series-title">
        <div className="card-head"><h2 id="series-title" className="section-title">{t.labs.series}</h2><span className="section-note">{labs.data.series.length}</span></div>
        <div className="table-wrap">
          <table className="lab-table" data-testid="lab-table">
            <thead>
              <tr><th scope="col">{t.labs.series}</th><th scope="col" className="num">{t.labs.latest}</th><th scope="col">Date</th><th scope="col">{t.record.source}</th></tr>
            </thead>
            <tbody>
              {labs.data.series.map((s) => {
                const o = s.latest;
                const k = key(s);
                return (
                  <tr key={k} aria-selected={k === code}>
                    <td>
                      <Link className="row-link" href={`/${lang}/patients/${pid}/labs?code=${encodeURIComponent(k)}`} scroll={false}>{s.concept.text}</Link>
                      <div className="muted" style={{ fontSize: 12.5 }}>
                        <span className="mono">{s.concept.code}</span> · {t.labs.count(s.count)} · {o.value?.ucum_check === "ok" ? t.labs.ucumOk : t.labs.ucumBad}
                      </div>
                    </td>
                    <td className="num"><span className="value">{o.value ? fmtNum(o.value.value, lang) : o.value_text ?? "—"}</span><span className="unit">{o.value?.unit}</span></td>
                    <td className="mono muted" style={{ whiteSpace: "nowrap" }}>{fmtDate(o.date, lang)}</td>
                    <td><Provenance p={o.provenance} lang={lang} compact /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
      <p className="section-note">{labs.data.note}</p>
    </div>
  );
}
