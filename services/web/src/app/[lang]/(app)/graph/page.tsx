import Link from "next/link";
import { ExternalLink, Search, ShieldAlert } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api, currentSession } from "@/lib/api";
import { features } from "@/lib/features";
import { ApiState } from "@/components/states";

interface GNode { node_id: string; kind: string; label: string; scheme: string | null; code: string | null; degree?: number }
interface GEvidence { source: string; record: string; url: string | null; bronze_sha256: string }
interface GEdge { edge_id: string; relation: string; method: string; weight: number; direction: "in" | "out"; neighbor: GNode; evidence: GEvidence[]; evidence_total: number }

// Meme contrainte que l'API (identifiants « mesh:breast neoplasms », « trial:NCT… »).
const NODE = /^[\p{L}\p{N}_ :,.'()/+-]{3,120}$/u;

export default async function GraphPage({ params, searchParams }: {
  params: Promise<{ lang: string }>; searchParams: Promise<{ q?: string; node?: string }>;
}) {
  const { lang } = (await params) as { lang: Locale };
  const sp = await searchParams;
  const t = await getDictionary(lang);
  const G = t.graph;
  const session = await currentSession();
  const allowed = !!session?.roles.some((r) => r === "clinician" || r === "researcher");
  const on = await features();
  const q = (sp.q ?? "").trim().slice(0, 80);
  const node = sp.node && NODE.test(sp.node) ? sp.node : null;

  const head = (
    <header className="page-head">
      <div>
        <h1 className="page-title">{G.title}</h1>
        <p className="page-lead">{G.lead}</p>
      </div>
      <span className="badge badge-experimental">{t.pilot.experimental}</span>
    </header>
  );
  if (!on.has("graph")) return <div className="stack">{head}<p className="notice"><ShieldAlert size={16} strokeWidth={1.5} aria-hidden />{G.disabled}</p></div>;
  if (!allowed) return <div className="stack">{head}<ApiState failure={{ ok: false, status: 403, kind: "forbidden" }} t={t} /></div>;

  const found = q.length >= 2 ? await api<{ concepts: GNode[] }>(`/api/v1/graph/concepts?q=${encodeURIComponent(q)}&limit=30`) : null;
  const nb = node ? await api<{ center: GNode; edges: GEdge[] }>(`/api/v1/graph/neighbors?node=${encodeURIComponent(node)}&limit=60`) : null;
  const href = (n: string) => `/${lang}/graph?${new URLSearchParams({ ...(q ? { q } : {}), node: n })}`;

  const groups = new Map<string, GEdge[]>();
  // Relations symetriques regroupees quel que soit le sens ; liens les plus etayes en premier.
  const SYMMETRIC = new Set(["co_indexed", "same_label"]);
  if (nb?.ok) for (const e of [...nb.data.edges].sort((a, b) => b.evidence_total - a.evidence_total || a.neighbor.label.localeCompare(b.neighbor.label))) {
    const k = `${SYMMETRIC.has(e.relation) ? "out" : e.direction}:${e.relation}`;
    groups.set(k, [...(groups.get(k) ?? []), e]);
  }
  const SRC: Record<string, string> = { pubmed: "PMID", europepmc: "Europe PMC", ctgov: "" };

  return (
    <div className="stack">
      {head}
      <p className="notice" data-testid="graph-notice"><ShieldAlert size={16} strokeWidth={1.5} aria-hidden />{G.notice}</p>
      <form className="card card-pad search-form" action={`/${lang}/graph`} method="get" role="search" data-testid="graph-search">
        <label className="field" style={{ flex: 1 }}>
          <span className="label">{G.query}</span>
          <span className="input-icon">
            <Search size={16} strokeWidth={1.5} aria-hidden />
            <input className="input" name="q" defaultValue={q} placeholder={G.placeholder} minLength={2} maxLength={80} required data-testid="graph-q" />
          </span>
        </label>
        <button className="btn" type="submit">{G.search}</button>
      </form>

      <div className="graph-layout">
        <section className="card card-pad" aria-label={G.query}>
          {!found ? <p className="section-note">{G.pick}</p> : !found.ok ? <ApiState failure={found} t={t} /> : found.data.concepts.length === 0 ? (
            <p className="section-note">{G.none}</p>
          ) : (
            <>
              <p className="section-note" style={{ marginBottom: 8 }}>{G.results(found.data.concepts.length)}</p>
              <ul className="concept-list" data-testid="graph-concepts">
                {found.data.concepts.map((c) => (
                  <li key={c.node_id}>
                    <Link href={href(c.node_id)} aria-current={c.node_id === node ? "true" : undefined}>
                      <span style={{ minWidth: 0 }}>
                        <span style={{ display: "block" }}>{c.label}</span>
                        <span className="kind">{G.kinds[c.kind] ?? c.kind}{c.code ? ` · ${c.code}` : ""}</span>
                      </span>
                      <span className="item-meta mono">{c.degree} {G.degree}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section className="card" aria-label={G.relations}>
          {!nb ? <div className="card-pad"><p className="section-note">{G.pick}</p></div> : !nb.ok ? <div className="card-pad"><ApiState failure={nb} t={t} /></div> : (
            <>
              <header className="card-head">
                <div style={{ minWidth: 0 }}>
                  <h2 className="section-title" data-testid="graph-center">{nb.data.center.label}</h2>
                  <p className="section-note" style={{ marginTop: 2 }}>
                    {G.kinds[nb.data.center.kind] ?? nb.data.center.kind}{nb.data.center.code ? ` · ${nb.data.center.scheme ?? ""} ${nb.data.center.code}` : ""}
                  </p>
                </div>
                <span className="item-meta">{G.links(nb.data.edges.length)}</span>
              </header>
              <div className="card-body" data-testid="graph-edges">
                {[...groups.entries()].map(([k, edges]) => {
                  const [dir, rel] = k.split(":");
                  return (
                    <div key={k} className="rel-group">
                      <div className="rel-head"><span>{(dir === "out" ? G.rel : G.relIn)[rel] ?? rel}</span><span className="mono">{edges.length}</span></div>
                      {edges.map((e) => (
                        <div key={e.edge_id} className="edge">
                          <Link className="inline-link" href={href(e.neighbor.node_id)}>{e.neighbor.label}</Link>
                          <span className="item-meta" title={G.method}>{e.method}</span>
                          <span className="edge-sources">
                            {e.evidence.map((ev) => ev.url ? (
                              <a key={`${ev.source}:${ev.record}`} href={ev.url} target="_blank" rel="noopener noreferrer">
                                {[SRC[ev.source], ev.record.replace(/^(MED|PMC|PPR):/, "")].filter(Boolean).join(" ")}<ExternalLink size={11} strokeWidth={1.5} aria-hidden />
                              </a>
                            ) : <span key={ev.record} className="mono">{ev.record}</span>)}
                            {e.evidence_total > e.evidence.length ? <span className="muted">{G.evidenceMore(e.evidence_total - e.evidence.length)}</span> : null}
                          </span>
                        </div>
                      ))}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
