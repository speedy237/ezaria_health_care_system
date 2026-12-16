"use client";
import { useEffect } from "react";

/** Enregistre le service worker (coquille et page hors ligne uniquement, jamais de donnees patient). */
export function SwRegister() {
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {});
  }, []);
  return null;
}
