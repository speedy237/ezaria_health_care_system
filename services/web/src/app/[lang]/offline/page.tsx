import { CloudOff } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";

export const dynamic = "force-static";

export default async function Offline({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const t = await getDictionary(lang);
  return (
    <main id="contenu" className="login-panel" style={{ minHeight: "calc(100dvh - var(--strip))" }}>
      <div className="login-card">
        <img src="/brand/ezaria-logo-on-light.svg" alt="Ezaria" width={160} height={48} style={{ width: 160, height: "auto" }} />
        <div className="state">
          <CloudOff size={22} strokeWidth={1.5} aria-hidden />
          <h1 className="state-title">{t.states.offline}</h1>
          <p>{t.states.offlineLead}</p>
          <a className="btn btn-quiet btn-sm" href={`/${lang}`}>{t.states.retry}</a>
        </div>
      </div>
    </main>
  );
}
