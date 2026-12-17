import Link from "next/link";
import { Search } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api, currentSession } from "@/lib/api";
import type { SearchResult } from "@/lib/types";
import { ApiState } from "@/components/states";
import { CitationCard } from "@/components/citation-card";
import { AskPanel } from "@/components/ask-panel";
import { features } from "@/lib/features";

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }) {
  const t = await getDictionary((await params).lang);
  return { title: t.literature.title };
}

const MODES = ["hybrid", "lexical", "dense"] as const;

export default async function Literature({ params, searchParams }: {
  params: Promise<{ lang: string }>; searchParams: Promise<{ tab?: string; q?: string; mode?: string; rerank?: string }>;
}) {
  const { lang } = (await params) as { lang: Locale };
  const sp = await searchParams;
  const t = await getDictionary(lang);
  const L = t.literature;
  const session = (await currentSession())!;
  const tab = sp.tab === "ask" ? "ask" : "search";
  const q = (sp.q ?? "").trim().slice(0, 1000);
  const mode = MODES.includes(sp.mode as (typeof MODES)[number]) ? sp.mode! : "hybrid";
  const rerank = sp.rerank !== "0";
  const allowed = session.roles.some((r) => r === "clinician" || r === "researcher");
  const res = allowed && tab === "search" && q.length >= 2
    ? await api<{ results: SearchResult[] }>("/api/v1/search", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q, mode, rerank, k: 10 }), timeoutMs: 120000,
      })
    : null;
  const cardLabels = { verified: L.verified, notVerified: L.notVerified, retracted: L.retracted, open: L.open, instructionLike: L.instructionLike };
  return (
    <>
      <header className="page-head">
        <div>
          <h1 className="page-title">{L.title}</h1>
          <p className="page-lead">{L.lead}</p>
        </div>
        <nav className="segmented" aria-label={L.title}>
          <Link href={`/${lang}/literature`} aria-current={tab === "search" ? "page" : undefined} data-testid="tab-search">{L.searchTab}</Link>
          <Link href={`/${lang}/literature?tab=ask`} aria-current={tab === "ask" ? "page" : undefined} data-testid="tab-ask">{L.askTab}</Link>
        </nav>
      </header>
      {!allowed ? <ApiState failure={{ ok: false, status: 403, kind: "forbidden" }} t={t} /> : tab === "ask" ? (
        <AskPanel labels={{
          ...cardLabels, question: L.question, placeholder: L.questionPlaceholder, ask: L.ask, stop: L.stop, asking: L.asking,
          stopped: L.stopped, answer: L.answer, evidenceOnly: L.evidenceOnly, evidenceOnlyLead: L.evidenceOnlyLead,
          abstention: L.abstention, abstentionLead: L.abstentionLead, claims: L.claims,
          rejectedOne: L.rejected(1), rejectedMany: L.rejected(2).replace("2", "#"), evidence: L.evidence, quote: L.quote,
          conflict: L.conflict, model: L.model, experimental: t.pilot.experimental,
          failed: { unavailable: t.states.unavailableLead, forbidden: t.states.forbiddenLead, unauthenticated: t.states.forbiddenLead, error: t.states.errorLead, not_found: t.states.notFoundLead },
        }} voice={(await features()).has("voice") ? { ...t.voice, duration: t.voice.duration(-1, -2).replace("-1.0", "{s}").replace("-2.0", "{p}") } : undefined} />
      ) : (
        <div className="stack">
          <form className="card card-pad search-form" action={`/${lang}/literature`} method="get" role="search" data-testid="search-form">
            <label className="field">
              <span className="label">{L.query}</span>
              <span className="input-icon">
                <Search size={16} strokeWidth={1.5} aria-hidden />
                <input className="input" type="search" name="q" defaultValue={q} placeholder={L.queryPlaceholder} minLength={2} maxLength={1000} required data-testid="search-input" />
              </span>
            </label>
            <label className="field">
              <span className="label">{L.mode}</span>
              <select className="select" name="mode" defaultValue={mode}>
                {MODES.map((m) => <option key={m} value={m}>{L.modes[m]}</option>)}
              </select>
            </label>
            <label className="check" style={{ height: 40 }}>
              <input type="hidden" name="rerank" value="0" />
              <input type="checkbox" name="rerank" value="1" defaultChecked={rerank} />
              {L.rerank}
            </label>
            <button className="btn" type="submit" data-testid="search-submit">{L.search}</button>
          </form>
          {res && !res.ok ? <ApiState failure={res} t={t} /> : null}
          {res && res.ok ? (
            <section aria-labelledby="res-title">
              <div className="section-head">
                <h2 id="res-title" className="section-title">{L.results(res.data.results.length)}</h2>
                <span className="section-note">{L.modes[mode]}{rerank ? ` + ${L.rerank.toLowerCase()}` : ""}</span>
              </div>
              {res.data.results.length === 0 ? <p className="empty-line">{L.noResults}</p> : res.data.results.map((r) => (
                <CitationCard key={r.citation.chunk_id} c={r.citation} rank={String(r.rank)} labels={cardLabels}
                  score={`${L.score} ${r.score}${r.rerank_score !== null ? ` · ${L.rerankScore} ${r.rerank_score}` : ""}`} />
              ))}
            </section>
          ) : null}
        </div>
      )}
    </>
  );
}
