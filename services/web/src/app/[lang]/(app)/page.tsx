import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { api, currentSession } from "@/lib/api";
import type { Patient, Status } from "@/lib/types";
import { ApiState } from "@/components/states";

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }) {
  const t = await getDictionary((await params).lang);
  return { title: t.home.title };
}

function capState(label: string): "operational" | "experimental" | "unknown" {
  if (label.startsWith("operational")) return "operational";
  if (label.startsWith("experimental")) return "experimental";
  return "unknown";
}

function detail(label: string): string {
  const m = label.match(/\((.*)\)$/);
  return m ? m[1] : "";
}

export default async function Home({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = (await params) as { lang: Locale };
  const t = await getDictionary(lang);
  const session = (await currentSession())!;
  const clinician = session.roles.includes("clinician");
  const reader = clinician || session.roles.includes("researcher");
  const [status, patients] = await Promise.all([
    api<Status>("/api/v1/status"),
    clinician ? api<{ patients: Patient[] }>("/api/v1/patients") : Promise.resolve(null),
  ]);

  return (
    <div className="stack" style={{ gap: 28 }}>
      <section className="hero" aria-labelledby="home-title">
        <img className="hero-mark" src="/brand/ezaria-mark-on-dark.svg" alt="" aria-hidden />
        <div style={{ position: "relative" }}>
          <h1 id="home-title" className="page-title">{t.home.title}</h1>
          <p className="page-lead">{t.home.lead}</p>
          <div className="hero-actions" style={{ marginTop: 20 }}>
            {clinician ? <Link className="btn" href={`/${lang}/patients`}>{t.home.openPatients}<ArrowRight size={16} strokeWidth={1.5} aria-hidden /></Link> : null}
            {reader ? <Link className={clinician ? "btn btn-quiet" : "btn"} href={`/${lang}/literature`}>{t.home.openLiterature}</Link> : null}
            {reader ? <Link className="btn btn-quiet" href={`/${lang}/imaging`}>{t.home.openImaging}</Link> : null}
          </div>
        </div>
        {patients?.ok ? (
          <p className="hero-figure" data-testid="patient-count">
            {patients.data.patients.length}
            <small>{t.home.patients(patients.data.patients.length)}</small>
          </p>
        ) : null}
      </section>

      <div className="grid grid-main">
        <section className="card" aria-labelledby="caps-title">
          <div className="card-head">
            <h2 id="caps-title" className="section-title">{t.home.capabilities}</h2>
            {status.ok ? <span className="section-note">{t.home.capabilitiesLead} <span className="mono">{status.data.version}</span></span> : null}
          </div>
          <div className="card-body">
            {status.ok ? (
              <ul className="cap-list" data-testid="capabilities">
                {Object.entries(status.data.capabilities).map(([key, label]) => {
                  const state = capState(label);
                  return (
                    <li key={key} className="cap" data-state={state}>
                      <span className="dot" aria-hidden />
                      <span className="cap-name">{t.home.caps[key] ?? key}</span>
                      <span className="cap-detail">
                        {state === "operational" ? t.home.operational : state === "experimental" ? t.home.experimental : t.home.unknownState}
                        {detail(label) ? <> · <span>{detail(label)}</span></> : null}
                      </span>
                    </li>
                  );
                })}
              </ul>
            ) : <ApiState failure={status} t={t} retryHref={`/${lang}`} />}
          </div>
        </section>

        <section className="card card-pad" aria-labelledby="you-title">
          <h2 id="you-title" className="section-title" style={{ marginBottom: 16 }}>{t.home.you}</h2>
          <dl className="kv">
            <dt>{t.nav.account}</dt><dd className="mono">{session.user}</dd>
            <dt>{t.home.yourRoles}</dt><dd>{session.roles.map((r) => t.roles[r]).join(", ")}</dd>
            <dt>{t.home.dataMode}</dt><dd>{t.home.dataModeValue}</dd>
            <dt>{t.pilot.short}</dt><dd className="mono">{status.ok ? status.data.pilot_status : "—"}</dd>
          </dl>
          {patients && !patients.ok ? <div style={{ marginTop: 16 }}><ApiState failure={patients} t={t} /></div> : null}
        </section>
      </div>
    </div>
  );
}
