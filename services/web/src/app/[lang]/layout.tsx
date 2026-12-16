import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans, Newsreader } from "next/font/google";
import { ShieldAlert } from "lucide-react";
import { getDictionary } from "@/i18n/dictionaries";
import { LOCALES } from "@/i18n/locales";
import { SwRegister } from "@/components/sw-register";
import "../globals.css";

const plexSans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex-sans", display: "swap" });
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex-mono", display: "swap" });
const newsreader = Newsreader({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-newsreader", display: "swap" });

export async function generateStaticParams() {
  return LOCALES.map((lang) => ({ lang }));
}

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }): Promise<Metadata> {
  const { lang } = await params;
  const t = await getDictionary(lang);
  return {
    title: { default: t.meta.title, template: `%s · ${t.meta.title}` },
    description: t.meta.description,
    applicationName: "Ezaria",
    appleWebApp: { capable: true, title: "Ezaria", statusBarStyle: "black-translucent" },
    robots: { index: false, follow: false },
  };
}

export const viewport: Viewport = {
  themeColor: [{ media: "(prefers-color-scheme: light)", color: "#06273A" }, { media: "(prefers-color-scheme: dark)", color: "#06273A" }],
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default async function RootLayout({ children, params }: { children: React.ReactNode; params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const t = await getDictionary(lang);
  return (
    <html lang={lang} className={`${plexSans.variable} ${plexMono.variable} ${newsreader.variable}`}>
      <body>
        <a className="skip" href="#contenu">{t.common.skip}</a>
        <div className="pilot-strip" role="note" data-testid="pilot-strip">
          <ShieldAlert size={14} strokeWidth={1.5} aria-hidden />
          <span>{t.pilot.strip}</span>
        </div>
        {children}
        <SwRegister />
      </body>
    </html>
  );
}
