"""Évaluation : pose une batterie de questions au RAG et mesure chaque étape.

    python evaluer.py                      # écrit docs/resultats.json

Le livre doit déjà être indexé (python rag.py indexer livre.txt) et la pile Docker lancée.
Les verdicts (juste / faux) et l'analyse sont rédigés à la main dans docs/resultats.md,
à partir du JSON produit ici.
"""
import json
import logging
import time
from pathlib import Path

import rag

QUESTIONS = [
    {"type": "nombre", "question": "Quelle somme Phileas Fogg parie-t-il au Reform-Club ?",
     "attendu": "Vingt mille livres (20 000 £)."},
    {"type": "nom propre", "question": "Comment s'appelle le domestique de Phileas Fogg ?",
     "attendu": "Passepartout (de son prénom Jean)."},
    {"type": "lieu", "question": "Dans quelle rue de Londres habite Phileas Fogg ?",
     "attendu": "Saville-row (au numéro 7)."},
    {"type": "sens",
     "question": "Pourquoi Phileas Fogg gagne-t-il finalement son pari alors qu'il se croit en retard ?",
     "attendu": "En voyageant vers l'est, il a gagné un jour sans s'en apercevoir : il est arrivé un jour "
                "plus tôt qu'il ne le croyait."},
    {"type": "hors du livre", "question": "Quel est le nom du chien de Phileas Fogg ?",
     "attendu": "Pas dans le livre (Phileas Fogg n'a pas de chien)."},
]
SORTIE = Path("docs/resultats.json")


def evaluer(entree: dict) -> dict:
    question = entree["question"]
    t0 = time.perf_counter()
    numeros = rag.rechercher(question)
    t1 = time.perf_counter()
    passages = rag.ajouter_voisins(numeros)
    t2 = time.perf_counter()
    meilleurs = rag.reranker(question, passages)
    t3 = time.perf_counter()
    reponse = rag.repondre(question, meilleurs)
    t4 = time.perf_counter()
    sources = [{"citation": f"[{i}]", "chunk": numeros[passages.index(p)], "debut": p[:160]}
               for i, p in enumerate(meilleurs, start=1)]
    return {**entree, "reponse": reponse, "sources": sources, "chunks_recherche": numeros,
            "durees_s": {"recherche": round(t1 - t0, 1), "voisins": round(t2 - t1, 1),
                         "reranking": round(t3 - t2, 1), "llm": round(t4 - t3, 1),
                         "total": round(t4 - t0, 1)}}


if __name__ == "__main__":
    logging.disable(logging.INFO)          # masque les traces HTTP de qdrant-client
    resultats = []
    for entree in QUESTIONS:
        print(f"→ {entree['question']}", flush=True)
        resultats.append(evaluer(entree))
        print(f"  {resultats[-1]['durees_s']['total']} s : {resultats[-1]['reponse'][:200]}", flush=True)
        SORTIE.write_text(json.dumps(resultats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
