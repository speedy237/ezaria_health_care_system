"use client";
import { useEffect, useRef, useState } from "react";
import { CircleStop, Send, ShieldAlert } from "lucide-react";
import type { AskResult } from "@/lib/types";
import { CitationCard, type CitationLabels } from "./citation-card";
import { VoiceInput, type VoiceLabels } from "./voice-input";

export interface AskLabels extends CitationLabels {
  question: string; placeholder: string; ask: string; stop: string; asking: string; stopped: string;
  answer: string; evidenceOnly: string; evidenceOnlyLead: string; abstention: string; abstentionLead: string;
  claims: string; rejectedOne: string; rejectedMany: string; evidence: string; quote: string; conflict: string; model: string;
  experimental: string; failed: Record<string, string>;
}

type State =
  | { s: "idle" } | { s: "loading"; started: number } | { s: "stopped" }
  | { s: "done"; data: AskResult } | { s: "error"; kind: string; reason?: string | null };

export function AskPanel({ labels, voice }: { labels: AskLabels; voice?: VoiceLabels }) {
  const [q, setQ] = useState("");
  const [st, setSt] = useState<State>({ s: "idle" });
  const [elapsed, setElapsed] = useState(0);
  const ctrl = useRef<AbortController | null>(null);

  useEffect(() => {
    if (st.s !== "loading") return;
    const id = setInterval(() => setElapsed(Math.round((Date.now() - st.started) / 1000)), 500);
    return () => clearInterval(id);
  }, [st]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (q.trim().length < 2 || st.s === "loading") return;
    ctrl.current = new AbortController();
    setElapsed(0);
    setSt({ s: "loading", started: Date.now() });
    try {
      const r = await fetch("/api/ask", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q.trim() }), signal: ctrl.current.signal,
      });
      const body = await r.json();
      setSt(r.ok ? { s: "done", data: body as AskResult } : { s: "error", kind: body.kind ?? "error", reason: body.reason });
    } catch (err) {
      setSt((err as Error).name === "AbortError" ? { s: "stopped" } : { s: "error", kind: "unavailable" });
    }
  }

  const d = st.s === "done" ? st.data : null;
  const claims = d?.generation.claims ?? [];
  const rejected = d?.generation.rejected_claims ?? 0;
  return (
    <div className="stack">
      <form className="card card-pad stack" style={{ gap: 12 }} onSubmit={submit} data-testid="ask-form">
        <label className="field">
          <span className="label">{labels.question}</span>
          <textarea className="textarea" value={q} onChange={(e) => setQ(e.target.value)} placeholder={labels.placeholder}
            maxLength={1000} rows={3} required data-testid="ask-input" />
        </label>
        {voice ? <VoiceInput labels={voice} onUse={(text) => setQ(text.slice(0, 1000))} /> : null}
        <div className="row" style={{ justifyContent: "space-between" }}>
          <span className="badge badge-experimental">{labels.experimental}</span>
          {st.s === "loading" ? (
            <button key="stop" type="button" className="btn btn-quiet" onClick={(e) => { e.preventDefault(); ctrl.current?.abort(); }} data-testid="ask-stop">
              <CircleStop size={16} strokeWidth={1.5} aria-hidden />{labels.stop}
            </button>
          ) : (
            <button key="ask" type="submit" className="btn" data-testid="ask-submit"><Send size={16} strokeWidth={1.5} aria-hidden />{labels.ask}</button>
          )}
        </div>
        {st.s === "loading" ? (
          <div className="stack" style={{ gap: 8 }} aria-live="polite">
            <div className="progress-line" aria-hidden />
            <p className="section-note">{labels.asking} <span className="mono">{elapsed} s</span></p>
          </div>
        ) : null}
        {st.s === "stopped" ? <p className="section-note" role="status">{labels.stopped}</p> : null}
        {st.s === "error" ? <p className="notice" role="alert"><ShieldAlert size={16} strokeWidth={1.5} aria-hidden />{labels.failed[st.kind] ?? labels.failed.error}{st.reason ? ` (${st.reason})` : ""}</p> : null}
      </form>

      {d ? (
        <section className="answer" aria-labelledby="answer-title" data-testid="ask-answer" data-answer-type={d.answer_type}>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <h2 id="answer-title" className="section-title">
              {d.answer_type === "generated_with_citations" ? labels.answer : d.answer_type === "evidence_only" ? labels.evidenceOnly : labels.abstention}
            </h2>
            {d.generation.provider ? <span className="muted mono" style={{ fontSize: 12 }}>{labels.model} : {d.generation.provider}</span> : null}
          </div>
          {d.answer_type === "abstention" ? <p className="secondary">{labels.abstentionLead} {d.abstain_reason ?? d.generation.abstain_reason ?? ""}</p> : null}
          {d.answer_type === "evidence_only" ? <p className="secondary">{labels.evidenceOnlyLead} {d.generation.reason ? <span className="mono">({d.generation.reason})</span> : null}</p> : null}
          {claims.length ? (
            <div>
              <h3 className="label" style={{ margin: "4px 0 4px" }}>{labels.claims}</h3>
              {claims.map((c, i) => (
                <div key={i} className="claim" data-testid="claim">
                  <p className="claim-text">{c.text}{c.citations.map((id) => <a key={id} className="cite-ref" href={`#cite-${id}`}>{id}</a>)}</p>
                  <p className="claim-quote"><span className="sr-only">{labels.quote} : </span>« {c.quote} »</p>
                </div>
              ))}
            </div>
          ) : null}
          {rejected ? <p className="section-note" style={{ marginTop: 8 }}>{rejected === 1 ? labels.rejectedOne : labels.rejectedMany.replace("#", String(rejected))}</p> : null}
          {d.generation.conflict ? <p className="notice" style={{ marginTop: 12 }}>{labels.conflict}</p> : null}
          <p className="section-note" style={{ marginTop: 16 }}>{d.disclaimer}</p>
        </section>
      ) : null}

      {d && d.evidence.length ? (
        <section aria-labelledby="ev-title">
          <div className="section-head"><h2 id="ev-title" className="section-title">{labels.evidence}</h2><span className="section-note">{d.evidence.length}</span></div>
          {d.evidence.map((e) => (
            <CitationCard key={e.passage_id} c={e.citation} rank={e.passage_id} score={`rerank ${e.rerank_score}`}
              labels={labels} instructionLike={e.instruction_like} testId="evidence" />
          ))}
        </section>
      ) : null}
    </div>
  );
}
