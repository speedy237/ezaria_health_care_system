import { redirect } from "next/navigation";
import { CheckCircle2, KeyRound } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { currentSession } from "@/lib/api";
import { LangSwitch } from "@/components/nav";

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }) {
  const t = await getDictionary((await params).lang);
  return { title: t.login.title };
}

export default async function Login({ params, searchParams }: {
  params: Promise<{ lang: string }>; searchParams: Promise<{ error?: string; next?: string; signedOut?: string }>;
}) {
  const { lang } = (await params) as { lang: Locale };
  const { error, next, signedOut } = await searchParams;
  const t = await getDictionary(lang);
  if (await currentSession()) redirect(next && next.startsWith(`/${lang}`) ? next : `/${lang}`);
  const href = `/auth/login?lang=${lang}${next ? `&next=${encodeURIComponent(next)}` : ""}`;
  return (
    <main id="contenu" className="login">
      <section className="login-brand">
        <img className="logo" src="/brand/ezaria-logo-on-dark.svg" alt="Ezaria HealthCare System" width={180} height={54} />
        <img className="login-mark" src="/brand/ezaria-mark-on-dark.svg" alt="" aria-hidden />
        <div>
          <h1>{t.login.title}</h1>
          <p className="lead">{t.login.lead}</p>
        </div>
        <ul className="login-facts">
          {t.login.facts.map((f) => <li key={f}><CheckCircle2 size={16} strokeWidth={1.5} aria-hidden />{f}</li>)}
        </ul>
      </section>
      <section className="login-panel">
        <div className="login-lang"><LangSwitch to={t.nav.languageCode} label={t.nav.language} /></div>
        <div className="login-card">
          <img src="/brand/ezaria-mark-on-light.svg" alt="" aria-hidden width={44} height={48} style={{ width: 44, height: "auto" }} />
          <h2>{t.pilot.short}</h2>
          {signedOut ? <p className="notice notice-ok" role="status"><CheckCircle2 size={16} strokeWidth={1.5} aria-hidden />{t.login.signedOut}</p> : null}
          {error ? <p className="notice" role="alert" data-testid="login-error">{t.login.errors[error] ?? t.states.errorLead}</p> : null}
          <a className="btn" href={href} data-testid="login-button"><KeyRound size={18} strokeWidth={1.5} aria-hidden />{t.login.action}</a>
          <p className="section-note">{t.login.note}</p>
        </div>
      </section>
    </main>
  );
}
