# Journal de bord

Mesures relevées pendant la réalisation du TP, sur la machine de travail.

**Machine** : Mac Apple Silicon, 8 Go de RAM, 8 cœurs ; Docker Desktop limité à 4 Go
(`docker info` : 3,83 Gio utilisables). Python 3.12. Image `ghcr.io/ggml-org/llama.cpp:server` du 16/12/2026.

## 16/12/2026 — Mise en route (issue #1)

### Premier essai : `docker-compose.yml` du prof, tel quel

- Qdrant et le reranker démarrent ; le reranker occupe déjà **1,25 Gio** pendant son chargement
  (contexte et micro-batch de 8 192 tokens, plusieurs slots parallèles).
- L'embedding est **tué par le noyau** (`Exited (137)`, manque de mémoire) pendant le chargement du LLM.
- Le LLM réserve un contexte de 32 768 tokens, charge le projecteur image de Qwen3.5 et garde par défaut
  jusqu'à 8 Go de cache de prompts en RAM : la pile complète ne tient pas dans 4 Go.

### Solution : `docker-compose.override.yml`

Docker Compose lit ce fichier automatiquement après celui du prof (qui reste intact). Il ne change que
les lignes `command` :

| Service | Réglage du prof | Override | Justification |
|---|---|---|---|
| embedding | `-c 8192 -ub 8192` | `-np 1 -c 2048 -b 2048 -ub 2048` | un chunk fait au plus ~600 tokens |
| reranker | `-c 8192 -ub 8192` | `-np 1 -c 4096 -b 4096 -ub 4096` | un passage (3 chunks + question) fait ~1 700 tokens |
| llm | `-c 32768` | `--no-mmproj -np 1 -c 12288 -cram 0` | le prompt (5 passages) fait ~8 000 tokens ; pas d'image ; pas de cache de prompts |

`-np 1` : un seul utilisateur, donc une seule requête à la fois. Pour revenir aux réglages d'origine
sur une machine plus grosse : `docker compose -f docker-compose.yml up`.

### Résultat

`python verifier.py` : **4 ✅** (9 s, modèles déjà chargés).

```
✅ Qdrant : OK, interface sur http://localhost:6333/dashboard
✅ Embedding : vecteur de 1024 nombres
✅ Reranker : bonne phrase 0.992, mauvaise phrase 0.0
✅ LLM : Bonjour. Comment puis-je vous aider aujourd'hui ?
```

Mémoire relevée avec `docker stats --no-stream`, pile au repos après `verifier.py` :

| Conteneur | Mémoire |
|---|---|
| llm (Qwen3.5 2B Q4_K_M) | 1,48 Gio |
| reranker (Qwen3-Reranker 0.6B Q4_K_M) | 742 Mio |
| embedding (Qwen3-Embedding 0.6B Q8_0) | 721 Mio |
| qdrant (vide) | 57 Mio |
| **Total pile TP** | **≈ 3,0 Gio sur 3,83 Gio** |

Remarque : une autre pile (`apirest`, ~0,3 Gio au repos) a redémarré seule à l'ouverture de Docker
(politique `unless-stopped`) ; elle tournait pendant ces mesures. Elle n'a pas été arrêtée car elle
n'appartient pas à ce projet. Marge restante : ~0,5 Gio.

Disque : volume `tp-rag_modeles` ≈ 3,0 Go (les trois GGUF du TP et le projecteur image de Qwen3.5,
téléchargé par le premier essai) ; image llama.cpp 1,24 Go, image Qdrant 0,3 Go.

## 16/12/2026 — Indexation (issue #2)

Étapes 1 à 4 de `rag.py` codées selon les docstrings, testées une à une :

- `decouper("livre.txt")` : **323 chunks** (le plus long fait 2 524 caractères) ;
- `embedding_dense` sur 8 chunks : 8 vecteurs de 1 024 nombres, norme 1,0 après renormalisation, **14 s** ;
- `vecteurs_bm25` : vecteur sparse d'environ 100 mots par chunk.

`python rag.py indexer livre.txt` : **6 min 02 s** (mesuré avec `/usr/bin/time -p`, environ 35 s par paquet
de 32 chunks ; le temps est presque entièrement celui du modèle d'embedding sur processeur).

Vérification (API Qdrant, celle qu'affiche le dashboard `http://localhost:6333/dashboard`) :

| Contrôle | Résultat |
|---|---|
| Statut de la collection `livre` | green |
| Nombre de points | **323** = nombre de chunks |
| Vecteur `dense` | 1 024 nombres, distance cosinus |
| Vecteur `bm25` | sparse, modificateur IDF |
| Point 0 / point 322 | en-tête / licence Project Gutenberg |

Mémoire pendant l'indexation : embedding 792 Mio (contre 721 Mio au repos), le reste inchangé ; aucun arrêt.

Limite notée : l'en-tête et la licence Project Gutenberg (en anglais) sont indexés avec le roman, comme le
prévoit le sujet ; ils peuvent remonter dans les recherches.

## 16/12/2026 — Question (issue #3)

Étapes 5 à 8 codées selon les docstrings. Contrôles unitaires sur la pile réelle :

- `rechercher` : 20 numéros de chunks en 0,9 s (fusion RRF dense + BM25 côté Qdrant) ;
- `ajouter_voisins` : 20 passages ; bords vérifiés : le chunk 0 donne [0, 1] (pas de -1), le dernier
  (322) donne [321, 322] (Qdrant ignore l'identifiant 323 absent) ;
- `reranker` trie par `relevance_score` décroissant et garde `N_FINAL` = 5 passages ;
- `repondre` numérote les passages `[1]`…`[5]` avec le prompt système du sujet, `temperature` 0,2.

Question du sujet : « Combien de jours Phileas Fogg a-t-il pour faire le tour du monde ? »

| Étape | Durée |
|---|---|
| Recherche hybride | 0,7 s |
| Voisins | < 0,1 s |
| Reranking (20 passages d'environ 4 500 caractères) | 92,7 s |
| LLM (5 passages, ~6 000 tokens de prompt) | 245,7 s |
| **Total** | **5 min 39 s** |

Réponse obtenue (extrait) :

> Selon les passages fournis, Phileas Fogg a **quatre-vingts jours** pour faire le tour du monde.
> Dans le passage [1], Phileas Fogg répond à Andrew Stuart : «--En quatre-vingts jours seulement...». […]

Verdict : **juste et sourcée** : le passage [1] (le pari au Reform-Club) contient bien la citation.
Limite : le petit LLM (2B) ajoute des justifications tirées de [3] et [4] qui sont approximatives (il
déduit la durée de détails qui ne la prouvent pas). La bonne réponse vient du bon passage, mais toutes les
citations ne sont pas aussi fiables ; voir l'évaluation (#4).
