"""Rend le JSON d'evaluation (python -m ezaria_api.rag.evaluate) en rapport Markdown."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(src: str, dst: str) -> None:
    r = json.loads(Path(src).read_text(encoding="utf-8"))
    out = ["# Rapport d'évaluation retrieval et citations (lot 03)", "",
           f"- Jeu : {r['eval_set']} ; {r['n_queries']} requêtes",
           (f"- Modèles : embedding `{r['models']['embedding']}`, reranker "
           f"`{r['models']['reranker']}`"),
           f"- Paramètres : {r['params']}",
           ("- Résultats mesurés par `python -m ezaria_api.rag.evaluate` sur le corpus réel du "
           "lot 02 ; JSON brut conservé à côté de ce rapport."), "",
           "| Configuration | Langue | n | Recall@1 | Recall@5 | Recall@10 | MRR@10 |",
           "|---|---|---|---|---|---|---|"]
    for name, s in r["summary"].items():
        for lang in ("en", "fr", "all"):
            m = s[lang]
            out.append(f"| {name} | {lang} | {m['n']} | {m['recall@1']} | {m['recall@5']} | "
                       f"{m['recall@10']} | {m['mrr@10']} |")
    out += ["", "| Configuration | Latence p50 (ms) | Latence max (ms) |", "|---|---|---|"]
    out += [f"| {n} | {s['latency_ms_p50']} | {s['latency_ms_max']} |"
            for n, s in r["summary"].items()]
    ab = r["summary"]["hybrid+rerank"]["abstention"]
    out += ["", "## Abstention (hybrid+rerank)", "",
            f"- Seuil : {ab['threshold']} (fixé avant l'évaluation)",
            f"- Requêtes hors corpus avec abstention : {ab['out_of_corpus_abstained']}",
            f"- Requêtes known-item avec réponse : {ab['known_item_answered']}",
            f"- Réponse et cible dans le top 5 : {ab['known_item_answered_and_target_top5']}", "",
            "## Citations", "",
            (f"- Citations vérifiées (identifiant présent et offsets identiques au texte source) : "
            f"{r['citations']['verified']}/{r['citations']['checked']}"), "",
            "## Échecs (hybrid+rerank, cible absente du top 5)", ""]
    fails = [q for q in r["per_query"] if q["config"] == "hybrid+rerank"
             and "recall@5" in q and not q["recall@5"]]
    out += [f"- {q['qid']} : rang {q['first_rank']}, top 3 = "
            f"{', '.join(p[1] for p in q['top'])}" for q in fails] or ["- aucun"]
    out += ["", "## Limites", "",
            "- Annotation rédigée par une IA, non experte ; known-item uniquement.",
            "- Fidélité et exactitude des réponses générées : non mesurées (aucun LLM, B1).",
            "- Erreurs critiques cliniques : non évaluables sans médecin référent (B8).", ""]
    Path(dst).write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
