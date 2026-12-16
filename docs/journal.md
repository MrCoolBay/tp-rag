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
