"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { ChevronRight, Search } from "lucide-react";

export interface PatientCard { id: string; name: string; initials: string; sub: string; synthetic: boolean; deceased: boolean }

export function PatientList({ items, lang, labels }: {
  items: PatientCard[]; lang: string;
  labels: { filter: string; none: string; synthetic: string; deceased: string; count: string[] };
}) {
  const [q, setQ] = useState("");
  const shown = useMemo(() => {
    const n = q.trim().toLowerCase();
    return n ? items.filter((p) => p.name.toLowerCase().includes(n)) : items;
  }, [q, items]);
  return (
    <>
      <div className="toolbar">
        <label className="input-icon">
          <span className="sr-only">{labels.filter}</span>
          <Search size={16} strokeWidth={1.5} aria-hidden />
          <input className="input" type="search" placeholder={labels.filter} value={q} onChange={(e) => setQ(e.target.value)} data-testid="patient-filter" />
        </label>
        <span className="section-note" aria-live="polite">{labels.count[shown.length] ?? labels.count.at(-1)!.replace("#", String(shown.length))}</span>
      </div>
      {shown.length === 0 ? <p className="empty-line">{labels.none}</p> : (
        <ul className="patient-list" data-testid="patient-list">
          {shown.map((p) => (
            <li key={p.id}>
              <Link className="patient" href={`/${lang}/patients/${p.id}`} data-testid="patient-card">
                <span className="patient-top">
                  <span className="avatar" aria-hidden>{p.initials}</span>
                  <span>
                    <span className="patient-name" style={{ display: "block" }}>{p.name}</span>
                    <span className="patient-sub">{p.sub}</span>
                  </span>
                </span>
                <span className="patient-foot">
                  <span className="row">
                    {p.synthetic ? <span className="badge badge-synthetic">{labels.synthetic}</span> : null}
                    {p.deceased ? <span className="badge">{labels.deceased}</span> : null}
                    <span className="mono muted">{p.id.slice(0, 8)}</span>
                  </span>
                  <ChevronRight size={18} strokeWidth={1.5} className="muted" aria-hidden />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
