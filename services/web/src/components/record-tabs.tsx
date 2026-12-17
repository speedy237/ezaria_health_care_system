"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, ClipboardList, FileText, FlaskConical } from "lucide-react";

export function RecordTabs({ base, labels, monitoring = false }: { base: string; labels: { summary: string; labs: string; trials: string; monitoring: string }; monitoring?: boolean }) {
  const pathname = usePathname();
  const tabs = [
    { href: base, label: labels.summary, Icon: FileText, key: "summary" },
    { href: `${base}/labs`, label: labels.labs, Icon: FlaskConical, key: "labs" },
    { href: `${base}/trials`, label: labels.trials, Icon: ClipboardList, key: "trials" },
    ...(monitoring ? [{ href: `${base}/monitoring`, label: labels.monitoring, Icon: Activity, key: "monitoring" }] : []),
  ];
  return (
    <nav className="tabs" aria-label={labels.summary}>
      {tabs.map(({ href, label, Icon, key }) => (
        <Link key={key} href={href} aria-current={pathname === href ? "page" : undefined} data-testid={`tab-${key}`}>
          <Icon size={16} strokeWidth={1.5} aria-hidden />{label}
        </Link>
      ))}
    </nav>
  );
}
