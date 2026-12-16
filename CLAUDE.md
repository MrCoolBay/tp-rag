# TP RAG hybride — consignes pour les agents

- Répondre et documenter en français ; le code et les identifiants restent en anglais.
- Une tâche = une issue. En la prenant : labels `vigie::doing` et `agent::claude`, lien du thread Delta en commentaire.
  En revue : `vigie::review`. Bloqué : `vigie::blocked` avec la raison en commentaire.
- Branches : une branche par issue, MR vers `main` ; jamais de push direct sur `main`.
- Décision durable = ADR dans `docs/adr/`.
- Aucun secret dans le dépôt : un secret passe par une variable d'environnement non suivie ; un `.env` suivi par git ne contient que de la configuration.
- Stack : Python 3.12, dépendances dans `requirements.txt`, environnement `.venv` (ignoré par git).
- Mac 8 Go, Docker limité à 4 Go : une seule pile Docker à la fois, l'arrêter (`docker compose down`) après usage.
- Dépôt repris de https://github.com/mattaiod/tp-rag (remote `upstream`) : garder l'historique et créditer l'auteur.
