import { redirect } from "next/navigation";
import { LogOut } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/locales";
import { currentSession } from "@/lib/api";
import { features } from "@/lib/features";
import { initials } from "@/lib/format";
import { LangSwitch, SideNav, TabBar, type NavItem } from "@/components/nav";

export default async function AppLayout({ children, params }: { children: React.ReactNode; params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const t = await getDictionary(lang);
  const session = await currentSession();
  if (!session) redirect(`/${lang}/login`);
  const roles = session.roles;
  const can = (...r: string[]) => roles.some((x) => r.includes(x));
  const items: NavItem[] = [
    { key: "home", label: t.nav.home, href: `/${lang}` },
    ...(can("clinician") ? [{ key: "patients" as const, label: t.nav.patients, href: `/${lang}/patients` }] : []),
    ...(can("clinician", "researcher") ? [
      { key: "literature" as const, label: t.nav.literature, href: `/${lang}/literature` },
      { key: "imaging" as const, label: t.nav.imaging, href: `/${lang}/imaging` },
    ] : []),
    ...(can("clinician", "researcher") && (await features()).has("graph")
      ? [{ key: "graph" as const, label: t.nav.graph, href: `/${lang}/graph` }] : []),
  ];
  const other = t.nav.languageCode as Locale;
  const signOut = (
    <form action="/auth/logout" method="post">
      <input type="hidden" name="lang" value={lang} />
      <button className="icon-btn" type="submit" title={t.nav.signOut} aria-label={t.nav.signOut} data-testid="sign-out">
        <LogOut size={18} strokeWidth={1.5} aria-hidden />
      </button>
    </form>
  );
  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href={`/${lang}`} aria-label="Ezaria">
          <img className="on-light" src="/brand/ezaria-logo-on-light.svg" alt="Ezaria HealthCare System" width={160} height={48} />
          <img className="on-dark" src="/brand/ezaria-logo-on-dark.svg" alt="" width={160} height={48} />
        </a>
        <SideNav items={items} label={t.nav.main} />
        <div className="sidebar-foot">
          <div className="user" data-testid="user">
            <span className="avatar" aria-hidden>{initials(session.name || session.user)}</span>
            <span>
              <span className="user-name">{session.name || session.user}</span>
              <span className="user-role" style={{ display: "block" }}>
                {roles.map((r) => t.roles[r]).join(", ")}
              </span>
            </span>
          </div>
          <div className="foot-actions">
            <LangSwitch to={other} label={t.nav.language} />
            {signOut}
          </div>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <a className="brand-mark" href={`/${lang}`} aria-label="Ezaria">
            <img className="on-light" src="/brand/ezaria-logo-on-light.svg" alt="Ezaria" width={120} height={36} />
            <img className="on-dark" src="/brand/ezaria-logo-on-dark.svg" alt="" width={120} height={36} />
          </a>
          <div className="row">
            <span className="avatar" title={session.name || session.user} aria-hidden>{initials(session.name || session.user)}</span>
            <LangSwitch to={other} label={t.nav.language} />
            {signOut}
          </div>
        </header>
        <main id="contenu" className="content">{children}</main>
        <TabBar items={items} label={t.nav.main} />
      </div>
    </div>
  );
}
