# ADR 0001 — Cadrage du projet

- Statut : accepté
- Date : 16/12/2026

## Idée

Réaliser entièrement le TP « RAG hybride en Python » (ESGI B1, Matteo Delandhuy) : poser une question sur Le Tour du monde en quatre-vingts jours et obtenir une réponse qui cite ses sources. Recherche hybride dense + BM25 dans Qdrant, ajout des voisins, reranking Qwen3, réponse Qwen3.5, le tout en local via docker compose. Livrer un dépôt public propre : code, tests, CI, résultats mesurés et README de rendu.

## Décisions de départ

| Sujet | Choix |
|---|---|
| Forge | GitHub `MrCoolBay/tp-rag` |
| Visibilité | public |
| Stack | Python 3.12 |
| Point de départ | https://github.com/mattaiod/tp-rag (historique conservé) |

Règle de rangement et stack par défaut : ADR 0003 du dépôt Vigie.

## Premières tâches

- Mise en route : pile Docker sous 4 Go et verifier.py tout vert
- Indexation : étapes 1 à 4 (decouper, embedding_dense, vecteurs_bm25, ranger)
- Question : étapes 5 à 8 (rechercher, ajouter_voisins, reranker, repondre)
- Évaluation : batterie de questions et résultats mesurés
- Qualité et rendu : tests, CI et README
