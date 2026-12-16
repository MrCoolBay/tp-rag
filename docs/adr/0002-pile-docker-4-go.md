# ADR 0002 — Pile Docker sous 4 Go par un override

- Statut : accepté
- Date : 16/12/2026

## Contexte

Le `docker-compose.yml` du sujet dimensionne les serveurs llama.cpp pour une machine confortable : contexte de
32 768 tokens pour le LLM, 8 192 pour l'embedding et le reranker, plusieurs slots parallèles, projecteur image de
Qwen3.5 et cache de prompts de 8 Go par défaut. Sur un Mac de 8 Go dont Docker est limité à 4 Go, l'embedding est
tué par manque de mémoire (`Exited (137)`). Le fichier du prof ne doit pas être modifié.

## Décision

Un `docker-compose.override.yml`, lu automatiquement par Compose, remplace uniquement les lignes `command` :
`-np 1` partout ; contextes ramenés à 2 048 (embedding), 4 096 (reranker) et 12 288 (LLM), dimensionnés sur les
tailles réelles du TP (chunk ≤ ~600 tokens, passage ≈ 1 700, prompt du LLM ≈ 6 000 à 8 000) ; `--no-mmproj` et
`-cram 0` pour le LLM. Mesures : pile au repos ≈ 3,0 Gio (voir `docs/journal.md`).

## Conséquences

- Une seule requête à la fois par service ; suffisant pour un utilisateur.
- Un prompt de plus de 12 288 tokens serait refusé par le LLM : à revoir si `N_FINAL` ou `CHUNK_SIZE` augmentent.
- Retour aux réglages du prof sur une machine plus grosse : `docker compose -f docker-compose.yml up`.
