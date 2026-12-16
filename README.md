# RAG hybride en Python — rendu du TP

[![CI](https://github.com/MrCoolBay/tp-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/MrCoolBay/tp-rag/actions/workflows/ci.yml)

Poser une question sur un livre (*Le Tour du monde en quatre-vingts jours*, Jules Verne) et obtenir une réponse
qui **cite ses sources**, entièrement en local : Qdrant et trois modèles Qwen servis par llama.cpp, lancés
par Docker Compose.

> Réalisation du TP « RAG hybride en Python » de **Matteo Delandhuy** ([mattaiod/tp-rag](https://github.com/mattaiod/tp-rag)) :
> le sujet, le `docker-compose.yml`, `verifier.py` et le squelette commenté de `rag.py` sont son travail, et
> l'historique de son dépôt est conservé. L'énoncé original est dans [docs/ENONCE.md](docs/ENONCE.md).

## Ce qui a été fait

- Les **8 fonctions** de `rag.py`, codées en suivant les consignes du sujet (docstrings conservées).
- Un **override Docker** pour faire tenir la pile dans 4 Go de RAM, sans toucher au fichier du prof
  ([ADR 0002](docs/adr/0002-pile-docker-4-go.md)).
- Une **évaluation mesurée** sur 5 questions ([docs/resultats.md](docs/resultats.md)), reproductible avec
  `evaluer.py`.
- Des **tests sans Docker**, **ruff** et une **CI** GitHub Actions ([ADR 0003](docs/adr/0003-qualite-tests-ci.md)).
- Un [journal de bord](docs/journal.md) avec toutes les mesures (mémoire, durées).

## Le pipeline

```mermaid
flowchart TB
    subgraph A["Phase A : indexation, une seule fois (6 min)"]
        L["livre.txt"] --> D["1. decouper : 323 chunks de 512 tokens, chevauchement 15 %"]
        D --> E["2. embedding_dense : vecteur de 1024 nombres (Qwen3-Embedding 0.6B)"]
        D --> B["3. vecteurs_bm25 : vecteur sparse des mots"]
        E --> R["4. ranger : collection livre dans Qdrant"]
        B --> R
    end
    subgraph Bq["Phase B : chaque question (environ 4 min 30 s)"]
        Q["Question"] --> S["5. rechercher : dense + BM25, fusion RRF, 20 chunks"]
        S --> V["6. ajouter_voisins : chunk n-1, n, n+1"]
        V --> K["7. reranker : 5 meilleurs passages (Qwen3-Reranker 0.6B)"]
        K --> P["8. repondre : réponse citant 1 à 5 (Qwen3.5 2B)"]
    end
    R -.-> S
```

Pourquoi **hybride** : l'embedding retrouve les passages par le sens (« voiture » ≈ « automobile »), BM25 par les
mots exacts (noms propres, nombres). Qdrant fusionne les deux classements (RRF). Le reranker, lent mais précis,
relit ensuite la question avec chaque passage ; le LLM ne voit que les 5 meilleurs et doit les citer, ou répondre
« Pas dans le livre ».

## Lancer le projet

Prérequis : Docker Desktop, Python 3.12, Git (détail pas à pas dans [docs/ENONCE.md](docs/ENONCE.md)).

```bash
docker compose up -d                 # Qdrant + 3 modèles (premier lancement : ~3 Go à télécharger)
docker compose ps                    # attendre que embedding, reranker et llm soient « healthy »

python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python verifier.py                   # 4 ✅

python rag.py indexer livre.txt      # environ 6 min
python rag.py demander "Combien de jours Phileas Fogg a-t-il pour faire le tour du monde ?"
python evaluer.py                    # facultatif : les 5 questions de l'évaluation (~25 min)

docker compose down                  # tout arrêter (les modèles restent dans le volume « modeles »)
```

`docker-compose.override.yml` est lu automatiquement : il règle les serveurs pour une machine de 8 Go. Sur une
machine plus puissante, revenir aux réglages du sujet avec `docker compose -f docker-compose.yml up`, et passer
aux grands modèles comme l'explique `.env`.

Développement (sans Docker) :

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

## Résultats

Machine : Mac 8 Go, Docker limité à 4 Go, tout sur processeur.

| Mesure | Valeur |
|---|---|
| Mémoire de la pile au repos (`docker stats`) | ≈ 3,0 Gio sur 3,83 Gio |
| Indexation du livre | 6 min 02 s pour 323 chunks |
| Question du sujet (« Combien de jours… ? ») | **« quatre-vingts jours »**, citée, en 5 min 39 s |
| Évaluation sur 5 questions | **4 justes sur 5**, 4 min 30 s en moyenne |

| Type | Question | Verdict |
|---|---|---|
| nombre | Quelle somme Phileas Fogg parie-t-il au Reform-Club ? | ✅ vingt mille livres |
| nom propre | Comment s'appelle le domestique de Phileas Fogg ? | ✅ Jean Passepartout |
| lieu | Dans quelle rue de Londres habite Phileas Fogg ? | ❌ « Pas dans le livre » (attendu : Saville-row) |
| sens | Pourquoi gagne-t-il son pari alors qu'il se croit en retard ? | ✅ un jour gagné en allant vers l'est (explication confuse) |
| hors du livre | Quel est le nom du chien de Phileas Fogg ? | ✅ « Pas dans le livre » |

Le temps d'une question se partage entre le reranking (~2 min) et le LLM (~2,5 min) ; la recherche hybride prend
environ une seconde. Détail, sources et analyse : [docs/resultats.md](docs/resultats.md).

## Choix faits

| Choix | Raison |
|---|---|
| Petits modèles (0.6B, 0.6B, 2B) | les seuls qui tiennent dans 4 Go ; les grands (4B, 9B) dépassent |
| Override Compose plutôt que modifier `docker-compose.yml` | le fichier du prof reste intact ; contextes dimensionnés sur les tailles réelles du TP |
| Code au plus près des consignes du sujet | le TP est pédagogique : chaque fonction suit sa docstring |
| Tests avec doublures HTTP et Qdrant | rapides (< 2 s), exécutables en CI sans les modèles |
| ruff sans tri des imports, sans `ruff format` | ne pas réécrire la mise en forme du code du prof |

## Limites

- **Mots absents du livre** : une question qui emploie un autre vocabulaire que le texte (« rue » au lieu de
  « Saville-row ») peut rater le bon chunk ; BM25 ne trouve que les mots exacts.
- **Petit LLM** : il peut citer un passage inexistant ([6]), se contredire, ou être trop prudent ; les citations
  ne sont pas vérifiées automatiquement.
- **Lenteur** : 3 à 6 minutes par question sur processeur.
- **Évaluation limitée** : 5 questions, une exécution chacune ; c'est un ordre de grandeur, pas une statistique.
- **Tests** : ils vérifient la logique du code, pas la qualité des réponses, qui se mesure avec `evaluer.py`.
- **Bruit indexé** : l'en-tête et la licence Project Gutenberg (en anglais) sont indexés avec le roman.

## Organisation du dépôt

| Fichier | Rôle |
|---|---|
| `rag.py` | le RAG : indexation (étapes 1 à 4) et question (étapes 5 à 8) |
| `evaluer.py` | la batterie de 5 questions, avec mesures |
| `verifier.py` | vérifie que les 4 services répondent (sujet) |
| `docker-compose.yml`, `.env` | la pile et le choix des modèles (sujet) |
| `docker-compose.override.yml` | les réglages pour 4 Go |
| `tests/` | tests pytest sans Docker |
| `docs/` | énoncé, journal, résultats, ADR |

Livre : *Le Tour du monde en quatre-vingts jours*, Jules Verne, via le Project Gutenberg (domaine public).
