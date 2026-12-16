"use client";
import { TriangleAlert } from "lucide-react";
import { usePathname } from "next/navigation";

export default function Error({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const en = usePathname().startsWith("/en");
  return (
    <div className="state" role="alert">
      <TriangleAlert size={22} strokeWidth={1.5} aria-hidden />
      <h2 className="state-title">{en ? "Unexpected error" : "Erreur inattendue"}</h2>
      <p>{en ? "The page could not be displayed. Try again; if it persists, check the server logs." : "La page n'a pas pu s'afficher. Réessayez ; si l'erreur persiste, consultez les journaux du serveur."}</p>
      <button className="btn btn-quiet btn-sm" onClick={reset}>{en ? "Try again" : "Réessayer"}</button>
    </div>
  );
}
