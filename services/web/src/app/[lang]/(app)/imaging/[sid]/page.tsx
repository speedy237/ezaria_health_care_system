import Link from "next/link";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api } from "@/lib/api";
import { config } from "@/lib/config";
import { fmtFixed, fmtNum } from "@/lib/format";
import type { ImagingModel, ImagingStudy } from "@/lib/types";
import { ApiState } from "@/components/states";
import { ImagingViewer } from "@/components/imaging-viewer";

export default async function Study({ params }: { params: Promise<{ lang: string; sid: string }> }) {
  const { lang, sid } = (await params) as { lang: Locale; sid: string };
  const t = await getDictionary(lang);
  const I = t.imaging;
  const back = <Link className="crumb" href={`/${lang}/imaging`}><ArrowLeft size={14} strokeWidth={1.5} aria-hidden />{I.title}</Link>;
  const res = await api<{ study: ImagingStudy; model: ImagingModel | null }>(`/api/v1/imaging/studies/${encodeURIComponent(sid)}`);
  if (!res.ok) return <>{back}<ApiState failure={res} t={t} retryHref={`/${lang}/imaging/${sid}`} /></>;
  const { study: s, model } = res.data;
  const ev = s.evaluation;
  const ohif = `${config.ohifUrl()}?StudyInstanceUIDs=${encodeURIComponent(s.study_uid)}`;
  return (
    <>
      {back}
      <header className="page-head">
        <div>
          <h1 className="page-title mono" style={{ fontFamily: "var(--font-mono)", fontSize: 28 }}>{s.case_id}</h1>
          <p className="page-lead">{I.notice}</p>
        </div>
        <div className="row">
          <span className="badge badge-experimental">{t.pilot.experimental}</span>
          <a className="btn btn-quiet btn-sm" href={ohif} target="_blank" rel="noreferrer noopener" title={I.ohifNote}>
            <ExternalLink size={14} strokeWidth={1.5} aria-hidden />{I.openOhif}
          </a>
        </div>
      </header>
      <ImagingViewer sid={s.id} hasSeg={s.has_segmentation} alt={`${I.case} ${s.case_id}`}
          labels={{ layers: I.layers, leftLung: I.leftLung, rightLung: I.rightLung, opacity: I.opacity, loading: I.loading, L: lang === "fr" ? "G" : "L", R: lang === "fr" ? "D" : "R" }}>
          {ev?.abstain ? <div className="notice" role="note"><p><b>{I.abstained}.</b> {I.abstainedLead}</p></div> : null}
          {!s.has_segmentation ? <p className="empty-line">{I.noSeg}</p> : null}
          {ev ? (
            <section className="card card-pad" aria-labelledby="case-title">
              <h2 id="case-title" className="section-title" style={{ marginBottom: 12 }}>{I.caseScore}</h2>
              <dl className="kv" data-testid="case-metrics">
                <dt>Dice</dt><dd className="mono">{fmtFixed(ev.model.dice, lang)} <span className="muted">({I.baseline.split(" (")[0].toLowerCase()} {fmtFixed(ev.baseline.dice, lang)})</span></dd>
                <dt>{I.left}</dt><dd className="mono">{fmtFixed(ev.model.dice_left, lang)}</dd>
                <dt>{I.right}</dt><dd className="mono">{fmtFixed(ev.model.dice_right, lang)}</dd>
                <dt>IoU</dt><dd className="mono">{fmtFixed(ev.model.iou, lang)}</dd>
                <dt>{I.uncertainty}</dt><dd className="mono">{ev.uncertainty.available ? fmtNum(ev.uncertainty.uncertain_fraction, lang, 3) : "—"}</dd>
                <dt>{I.flags}</dt><dd>{ev.quality_flags.length ? ev.quality_flags.join(", ") : "—"}</dd>
                <dt>{lang === "fr" ? "Étiquette source" : "Source label"}</dt><dd>{ev.label_abnormal ? I.tb : I.normal}</dd>
              </dl>
              <p className="section-note" style={{ marginTop: 12 }}>{I.patientSide}</p>
            </section>
          ) : null}
          {model ? (
            <section className="card card-pad" aria-labelledby="model-title">
              <h2 id="model-title" className="section-title" style={{ marginBottom: 12 }}>{I.model}</h2>
              <dl className="kv">
                <dt>{I.model}</dt><dd className="mono">{model.model}</dd>
                <dt>{I.preprocessing}</dt><dd style={{ fontSize: 13.5 }}>{model.preprocessing}</dd>
                <dt>{I.weights}</dt><dd className="hash">{model.weights_sha256}</dd>
              </dl>
              <p className="section-note" style={{ marginTop: 12 }}>{model.weights_training_data} · {model.status}</p>
              <p className="section-note" style={{ marginTop: 4 }}>DICOM <span className="mono">{s.pseudo_id}</span> · {s.modalities.join(", ")}</p>
            </section>
          ) : null}
      </ImagingViewer>
    </>
  );
}
