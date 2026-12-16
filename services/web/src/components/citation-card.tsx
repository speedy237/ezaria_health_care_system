import { ExternalLink, ShieldCheck, ShieldQuestion, TriangleAlert } from "lucide-react";
import type { Citation } from "@/lib/types";
import { safeExternalUrl } from "@/lib/format";

export interface CitationLabels { verified: string; notVerified: string; retracted: string; open: string; instructionLike: string }

/** Carte de preuve : identifiants, extrait exact, verification et lien vers la source. */
export function CitationCard({ c, rank, score, labels, instructionLike = false, testId = "citation" }: {
  c: Citation; rank: string; score?: string; labels: CitationLabels; instructionLike?: boolean; testId?: string;
}) {
  const url = safeExternalUrl(Object.values(c.urls)[0]);
  const ids = Object.entries(c.identifiers);
  return (
    <article className="citation" data-testid={testId} id={`cite-${rank}`}>
      <div className="citation-head">
        <span className="citation-rank">{rank}</span>
        <div style={{ flex: 1, minWidth: 0 }}>
          <h3 className="citation-title">{c.title}</h3>
          <div className="row" style={{ marginTop: 6 }}>
            {ids.map(([k, v]) => <span key={k} className="prov"><b>{k.toUpperCase() === "NCT" ? "NCT" : k}</b><span>{v}</span></span>)}
            <span className="muted mono" style={{ fontSize: 11.5 }}>{c.field} [{c.offsets[0]}–{c.offsets[1]}]</span>
          </div>
        </div>
        {url ? (
          <a className="icon-btn" href={url} target="_blank" rel="noreferrer noopener" title={labels.open} aria-label={labels.open}>
            <ExternalLink size={16} strokeWidth={1.5} aria-hidden />
          </a>
        ) : null}
      </div>
      <p className="excerpt">{c.excerpt}</p>
      <div className="citation-foot">
        {c.verification.verified
          ? <span className="badge badge-ok"><ShieldCheck strokeWidth={1.5} aria-hidden />{labels.verified}</span>
          : <span className="badge badge-experimental"><ShieldQuestion strokeWidth={1.5} aria-hidden />{labels.notVerified}</span>}
        {c.retracted ? <span className="badge badge-danger"><TriangleAlert strokeWidth={1.5} aria-hidden />{labels.retracted}</span> : null}
        {instructionLike ? <span className="badge badge-experimental" title={labels.instructionLike}><TriangleAlert strokeWidth={1.5} aria-hidden />{labels.instructionLike}</span> : null}
        {score ? <span className="muted mono" style={{ fontSize: 11.5, marginLeft: "auto" }}>{score}</span> : null}
      </div>
    </article>
  );
}
