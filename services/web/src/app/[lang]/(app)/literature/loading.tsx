import { Skeleton } from "@/components/states";

/** Recherche hybride + reclassement sur CPU : plusieurs secondes, on le dit. */
export default function Loading() {
  return (
    <div className="stack" aria-busy="true">
      <Skeleton h={40} w="30%" />
      <div className="card card-pad stack" style={{ gap: 12 }}>
        <div className="progress-line" aria-hidden />
        <p className="section-note" role="status">Recherche dans le corpus local (reclassement sur processeur, 5 à 30 s) · Searching the local corpus (CPU reranking, 5 to 30 s)</p>
      </div>
      <Skeleton h={140} />
      <Skeleton h={140} />
    </div>
  );
}
