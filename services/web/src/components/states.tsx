import { CloudOff, Lock, SearchX, TriangleAlert } from "lucide-react";
import type { ApiResult } from "@/lib/api";
import type { Dict } from "@/i18n/dictionaries";

type Failure = Exclude<ApiResult<never>, { ok: true }>;

/** Etat d'erreur explicite : jamais de donnee de remplacement. */
export function ApiState({ failure, t, retryHref }: { failure: Failure; t: Dict; retryHref?: string }) {
  const map = {
    unavailable: { Icon: CloudOff, title: t.states.unavailable, lead: t.states.unavailableLead },
    forbidden: { Icon: Lock, title: t.states.forbidden, lead: t.states.forbiddenLead },
    not_found: { Icon: SearchX, title: t.states.notFound, lead: t.states.notFoundLead },
    unauthenticated: { Icon: Lock, title: t.states.forbidden, lead: t.states.forbiddenLead },
    error: { Icon: TriangleAlert, title: t.states.error, lead: t.states.errorLead },
  } as const;
  const { Icon, title, lead } = map[failure.kind];
  return (
    <div className="state" role="alert" data-testid={`state-${failure.kind}`}>
      <Icon size={22} strokeWidth={1.5} aria-hidden />
      <h2 className="state-title">{title}</h2>
      <p>{lead}</p>
      {failure.reason ? <p className="muted mono">{t.states.reason} : {failure.reason}</p> : null}
      {retryHref ? <a className="btn btn-quiet btn-sm" href={retryHref}>{t.states.retry}</a> : null}
    </div>
  );
}

export function Skeleton({ h = 16, w = "100%" }: { h?: number; w?: number | string }) {
  return <div className="skeleton" style={{ height: h, width: w }} aria-hidden />;
}
