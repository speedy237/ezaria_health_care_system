"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookOpenCheck, LayoutGrid, Languages, ScanLine, Share2, Users } from "lucide-react";

export type NavKey = "home" | "patients" | "literature" | "imaging" | "graph";
const ICONS = { home: LayoutGrid, patients: Users, literature: BookOpenCheck, imaging: ScanLine, graph: Share2 };

export interface NavItem { key: NavKey; label: string; href: string }

function isActive(pathname: string, href: string, key: NavKey) {
  return key === "home" ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
}

export function SideNav({ items, label }: { items: NavItem[]; label: string }) {
  const pathname = usePathname();
  return (
    <nav aria-label={label}>
      <ul className="nav">
        {items.map(({ key, label: l, href }) => {
          const Icon = ICONS[key];
          return (
            <li key={key}>
              <Link href={href} aria-current={isActive(pathname, href, key) ? "page" : undefined} data-testid={`nav-${key}`}>
                <Icon size={18} strokeWidth={1.5} aria-hidden />
                <span>{l}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function TabBar({ items, label }: { items: NavItem[]; label: string }) {
  const pathname = usePathname();
  return (
    <nav className="tabbar" aria-label={label}>
      {items.map(({ key, label: l, href }) => {
        const Icon = ICONS[key];
        return (
          <Link key={key} href={href} aria-current={isActive(pathname, href, key) ? "page" : undefined}>
            <Icon size={20} strokeWidth={1.5} aria-hidden />
            <span>{l}</span>
          </Link>
        );
      })}
    </nav>
  );
}

export function LangSwitch({ to, label }: { to: string; label: string }) {
  const pathname = usePathname();
  const rest = pathname.split("/").slice(2).join("/");
  return (
    <Link className="icon-btn" href={`/${to}${rest ? `/${rest}` : ""}`} hrefLang={to} title={label} aria-label={label} data-testid="lang-switch">
      <Languages size={18} strokeWidth={1.5} aria-hidden />
    </Link>
  );
}
