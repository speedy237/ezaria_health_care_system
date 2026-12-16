import Link from "next/link";
import { Info } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api } from "@/lib/api";
import { fmtFixed, fmtNum } from "@/lib/format";
import type { ImagingList, MetricSummary } from "@/lib/types";
import { ApiState } from "@/components/states";

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }) {
  const t = await getDictionary((await params).lang);
  return { title: t.imaging.title };
}

export default async function Imaging({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = (await params) as { lang: Locale };
  const t = await getDictionary(lang);
  const I = t.imaging;
  const res = await api<ImagingList>("/api/v1/imaging/studies");
  const head = (
    <header className="page-head">
      <div>
        <h1 className="page-title">{I.title}</h1>
        <p className="page-lead">{I.lead}</p>
      </div>
      <span className="badge badge-experimental">{t.pilot.experimental}</span>
    </header>
  );
  if (!res.ok) return <>{head}<ApiState failure={res} t={t} retryHref={`/${lang}/imaging`} /></>;
  const d = res.data;
  const m = (k: string) => d.summary[k] as MetricSummary | null | undefined;
  const dice = m("model.dice"), base = m("baseline.dice");
  const better = d.summary["model_better_than_baseline"] as number | null;
  const abst = d.summary["abstentions"] as number | null;
  const secs = d.summary["seconds_per_image_model"] as number | null;
  const n = d.dataset?.cases ?? dice?.n ?? 0;
  return (
    <div className="stack">
      {head}
      <div className="notice" role="note"><Info size={16} strokeWidth={1.5} aria-hidden /><p>{I.notice}</p></div>

      {dice ? (
        <section className="card" aria-labelledby="eval-title">
          <div className="card-head">
            <h2 id="eval-title" className="section-title">{I.evaluation}</h2>
            <span className="section-note">{I.evaluationLead(n)}</span>
          </div>
          <div className="metric-row" data-testid="imaging-metrics">
            <div><b>{fmtFixed(dice.mean, lang)}</b><span>{I.dice} · {I.ci} {fmtFixed(dice.ci95_mean[0], lang)}–{fmtFixed(dice.ci95_mean[1], lang)}</span></div>
            <div><b>{base ? fmtFixed(base.mean, lang) : "—"}</b><span>{I.baseline}</span></div>
            <div><b>{better ?? "—"}<small className="muted" style={{ fontSize: 16 }}> / {n}</small></b><span>{I.better}</span></div>
            <div><b>{abst ?? "—"}</b><span>{I.abstentions} · {fmtNum(secs, lang, 1)} {I.perImage}</span></div>
          </div>
          <div className="card-body stack" style={{ gap: 10, borderTop: "1px solid var(--line)" }}>
            {[["model.dice_left", I.left], ["model.dice_right", I.right]].map(([k, label]) => {
              const v = m(k);
              return v ? (
                <div key={k} className="row" style={{ flexWrap: "nowrap" }}>
                  <span style={{ width: 120, fontSize: 13.5 }} className="secondary">{label}</span>
                  <div className="bar" style={{ flex: 1 }}><i style={{ width: `${v.mean * 100}%` }} /></div>
                  <span className="mono" style={{ width: 56, textAlign: "right", fontSize: 13 }}>{fmtFixed(v.mean, lang)}</span>
                </div>
              ) : null;
            })}
            {base ? (
              <div className="row" style={{ flexWrap: "nowrap" }}>
                <span style={{ width: 120, fontSize: 13.5 }} className="secondary">{lang === "fr" ? "référence" : "reference"}</span>
                <div className="bar base" style={{ flex: 1 }}><i style={{ width: `${base.mean * 100}%` }} /></div>
                <span className="mono" style={{ width: 56, textAlign: "right", fontSize: 13 }}>{fmtFixed(base.mean, lang)}</span>
              </div>
            ) : null}
            {d.model ? <p className="section-note">{I.model} : <span className="mono">{d.model.model} {d.model.torchxrayvision}</span> · {d.model.status}</p> : null}
          </div>
        </section>
      ) : null}

      <section aria-labelledby="studies-title">
        <div className="section-head"><h2 id="studies-title" className="section-title">{I.studies}</h2><span className="section-note">{d.studies.length}</span></div>
        <ul className="studies" data-testid="studies">
          {d.studies.map((s) => (
            <li key={s.id}>
              <Link className="study" href={`/${lang}/imaging/${s.id}`} data-testid="study">
                <span className="study-thumb">
                  <img src={`/api/imaging/${s.id}/image`} alt={`${I.case} ${s.case_id}`} loading="lazy" />
                  {s.has_segmentation ? [1, 2].map((n2) => (
                    <span key={n2} className="layer mask" aria-hidden style={{
                      position: "absolute", inset: 0, opacity: 0.4, backgroundColor: n2 === 1 ? "var(--lung-left)" : "var(--lung-right)",
                      WebkitMaskImage: `url(/api/imaging/${s.id}/mask/${n2})`, maskImage: `url(/api/imaging/${s.id}/mask/${n2})`,
                      WebkitMaskSize: "contain", maskSize: "contain", WebkitMaskRepeat: "no-repeat", maskRepeat: "no-repeat",
                      WebkitMaskPosition: "center", maskPosition: "center",
                    }} />
                  )) : null}
                </span>
                <span className="study-body">
                  <span className="study-id">{s.case_id}</span>
                  <span className="row">
                    {s.evaluation ? <span className="badge">{s.evaluation.label_abnormal ? I.tb : I.normal}</span> : null}
                    {s.evaluation?.abstain ? <span className="badge badge-experimental">{I.abstained}</span> : null}
                  </span>
                  {s.evaluation ? <span className="muted" style={{ fontSize: 12.5 }}>Dice <span className="mono">{fmtFixed(s.evaluation.model.dice, lang)}</span></span> : null}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
