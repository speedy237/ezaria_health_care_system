import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api } from "@/lib/api";
import { features } from "@/lib/features";
import { cleanName, fmtDate, initials } from "@/lib/format";
import type { Patient } from "@/lib/types";
import { ApiState } from "@/components/states";
import { Provenance } from "@/components/provenance";
import { RecordTabs } from "@/components/record-tabs";

export default async function RecordLayout({ children, params }: { children: React.ReactNode; params: Promise<{ lang: string; pid: string }> }) {
  const { lang, pid } = (await params) as { lang: Locale; pid: string };
  const t = await getDictionary(lang);
  const back = <Link className="crumb" href={`/${lang}/patients`}><ArrowLeft size={14} strokeWidth={1.5} aria-hidden />{t.record.back}</Link>;
  const res = await api<{ patient: Patient }>(`/api/v1/patients/${encodeURIComponent(pid)}`);
  if (!res.ok) return <>{back}<ApiState failure={res} t={t} retryHref={`/${lang}/patients/${pid}`} /></>;
  const p = res.data.patient;
  const on = await features();
  return (
    <>
      {back}
      <header className="record-head">
        <span className="avatar" aria-hidden>{initials(p.display_name)}</span>
        <div style={{ minWidth: 0, flex: 1 }}>
          <h1 className="page-title" data-testid="patient-name">{cleanName(p.display_name)}</h1>
          <p className="secondary" style={{ marginTop: 4 }}>
            {[t.patients.gender[p.gender ?? "unknown"] ?? p.gender, t.patients.age(p.age_years), `${t.patients.born} ${fmtDate(p.birth_date, lang)}`].join(" · ")}
          </p>
        </div>
        <div className="row">
          {p.synthetic ? <span className="badge badge-synthetic" data-testid="synthetic-badge">{t.pilot.synthetic}</span> : null}
          {p.deceased ? <span className="badge">{t.patients.deceased}</span> : null}
          <Provenance p={p.provenance} lang={lang} />
        </div>
      </header>
      <RecordTabs base={`/${lang}/patients/${pid}`} labels={t.record.tabs} monitoring={on.has("monitoring")} />
      {children}
    </>
  );
}
