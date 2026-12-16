import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api, currentSession } from "@/lib/api";
import { cleanName, fmtDate, initials } from "@/lib/format";
import type { Patient } from "@/lib/types";
import { ApiState } from "@/components/states";
import { PatientList } from "@/components/patient-list";

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }) {
  const t = await getDictionary((await params).lang);
  return { title: t.patients.title };
}

export default async function Patients({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = (await params) as { lang: Locale };
  const t = await getDictionary(lang);
  const session = (await currentSession())!;
  const head = (
    <header className="page-head">
      <div>
        <h1 className="page-title">{t.patients.title}</h1>
        <p className="page-lead">{t.patients.lead}</p>
      </div>
    </header>
  );
  if (!session.roles.includes("clinician")) {
    return <>{head}<div className="notice"><p>{t.patients.researcherOnly}</p></div></>;
  }
  const res = await api<{ patients: Patient[] }>("/api/v1/patients");
  if (!res.ok) return <>{head}<ApiState failure={res} t={t} retryHref={`/${lang}/patients`} /></>;
  const items = res.data.patients.map((p) => ({
    id: p.id,
    name: cleanName(p.display_name),
    initials: initials(p.display_name),
    sub: [t.patients.gender[p.gender ?? "unknown"] ?? p.gender, t.patients.age(p.age_years), `${t.patients.born} ${fmtDate(p.birth_date, lang)}`].join(" · "),
    synthetic: p.synthetic,
    deceased: p.deceased,
  }));
  const counts = Array.from({ length: items.length + 1 }, (_, n) => t.patients.count(n));
  return (
    <>
      {head}
      {items.length === 0 ? <p className="empty-line">{t.patients.empty}</p> : (
        <PatientList items={items} lang={lang} labels={{
          filter: t.patients.filter, none: t.patients.none, synthetic: t.pilot.synthetic,
          deceased: t.patients.deceased, count: counts,
        }} />
      )}
    </>
  );
}
