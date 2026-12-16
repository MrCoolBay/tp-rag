# ADR 0003 — Tests sans Docker, ruff et CI GitHub Actions

- Statut : accepté
- Date : 16/12/2026

## Contexte

Les services (Qdrant, trois modèles) demandent plusieurs Go et des minutes de calcul : impossible à lancer dans
une CI gratuite, et trop lent pour tester à chaque modification.

## Décision

- **Tests pytest sans Docker** : `requests.post` et le client Qdrant sont remplacés par des doublures ;
  `tests/conftest.py` neutralise le constructeur de `SparseTextEmbedding` pour que l'import de `rag` ne
  télécharge pas le modèle BM25. Les tests couvrent la logique écrite dans le TP (renormalisation, paquets,
  voisins, tri du reranker, format du prompt), pas la qualité des modèles, mesurée à part (`docs/resultats.md`).
- **ruff** (version épinglée dans `requirements-dev.txt`, configuration dans `pyproject.toml`) : règles par
  défaut, 120 colonnes comme le sujet, sans `I001` (le sujet aligne des commentaires derrière ses imports) ; seul
  `verifier.py` du sujet est exempté de `BLE001`. Pas de `ruff format` imposé, pour ne pas réécrire le code du prof.
- **CI GitHub Actions** (`.github/workflows/ci.yml`) : lint puis tests, sur chaque PR et sur `main`.

## Conséquences

- Une régression de la logique du TP casse la CI ; une régression de qualité des réponses ne la casse pas :
  elle se mesure en relançant `python evaluer.py` avec la pile.
