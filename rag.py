"""
TP — RAG hybride : poser une question sur un livre et obtenir une réponse qui cite ses sources.

À vous de coder les 8 fonctions marquées « À CODER », dans l'ordre, en testant chacune
(un print() de ce que vous obtenez avant de passer à la suivante).

    python rag.py indexer livre.txt     # étapes 1 à 4 : on range le livre dans Qdrant (une seule fois)
    python rag.py demander "Combien de jours Phileas Fogg a-t-il pour faire le tour du monde ?"
                                        # étapes 5 à 8 : on cherche, on trie, on répond

Avant de lancer ce fichier : « docker compose up » doit tourner, et « python verifier.py » doit être tout vert.
"""
import math
import sys

import requests                                       # pour appeler les serveurs de modèles (HTTP)
from fastembed import SparseTextEmbedding             # pour calculer les vecteurs BM25
from llama_index.core import SimpleDirectoryReader    # pour lire le livre (PDF ou .txt)
from llama_index.core.node_parser import SentenceSplitter  # pour découper le livre en chunks
from qdrant_client import QdrantClient, models        # pour parler à Qdrant

# ---------------------------------------------------------------------------------------------
# Les adresses des serveurs, lancés par « docker compose up »
# ---------------------------------------------------------------------------------------------
QDRANT_URL = "http://localhost:6333"                      # la base de données vectorielle
EMBEDDING_URL = "http://localhost:8101/v1/embeddings"     # le modèle d'embedding (texte -> vecteur)
RERANK_URL = "http://localhost:8102/v1/rerank"            # le reranker (note chaque passage)
LLM_URL = "http://localhost:8103/v1/chat/completions"     # le LLM (écrit la réponse)

# ---------------------------------------------------------------------------------------------
# Les réglages du TP
# ---------------------------------------------------------------------------------------------
COLLECTION = "livre"     # le nom de la « table » dans Qdrant
CHUNK_SIZE = 512         # taille d'un chunk, en tokens : assez long pour garder une idée entière
CHUNK_OVERLAP = 77       # 15 % de 512 : la fin d'un chunk est répétée au début du suivant,
                         # pour ne pas couper une phrase importante en deux
DIMENSIONS = 1024        # nombres gardés par vecteur : 1024 avec le petit modèle d'embedding (0.6B,
                         # celui par défaut). Avec le grand (4B, qui en donne 2560) : mettez 1536.
N_RECHERCHE = 20         # nombre de chunks rapportés par la recherche hybride (puis reranqués)
N_FINAL = 5              # nombre de passages gardés après le reranking et donnés au LLM
# Le modèle d'embedding Qwen3 a été entraîné avec cette phrase devant chaque QUESTION
# (pas devant les chunks) : elle lui dit « ceci est une question, cherche les passages qui y répondent ».
INSTRUCTION = "Instruct: Given a question, retrieve passages of the book that answer it\nQuery: "

# ---------------------------------------------------------------------------------------------
# Les outils, déjà prêts : utilisez-les dans vos fonctions
# ---------------------------------------------------------------------------------------------
splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)  # coupe aux fins de phrases
bm25 = SparseTextEmbedding("Qdrant/bm25")   # calcule les vecteurs sparse (se télécharge au 1er lancement)
client = QdrantClient(url=QDRANT_URL)       # la connexion à Qdrant


# =============================================================================================
# PHASE A — INDEXATION : on prépare le livre une seule fois (étapes 1 à 4)
# =============================================================================================

def decouper(fichier: str) -> list[str]:
    """Étape 1 — CHUNKING. À CODER.

    Pourquoi : on ne peut pas envoyer tout le livre au LLM (trop long pour sa fenêtre de contexte).
    On le coupe donc en petits morceaux (chunks), dans lesquels on cherchera ensuite.

    Quoi faire :
      1. Lire le livre : documents = SimpleDirectoryReader(input_files=[fichier]).load_data()
      2. Le découper : nodes = splitter.get_nodes_from_documents(documents)
      3. Renvoyer la liste des textes : [node.get_content() for node in nodes]
    L'ordre compte : la position d'un chunk dans la liste sera son numéro (0, 1, 2...),
    et c'est grâce à ce numéro qu'on retrouvera ses voisins à l'étape 6.
    """
    documents = SimpleDirectoryReader(input_files=[fichier]).load_data()
    nodes = splitter.get_nodes_from_documents(documents)
    return [node.get_content() for node in nodes]


def embedding_dense(textes: list[str]) -> list[list[float]]:
    """Étape 2 — EMBEDDING DENSE. À CODER.

    Pourquoi : un ordinateur ne compare pas des phrases, il compare des nombres. Le modèle
    d'embedding transforme chaque texte en vecteur ; deux textes de sens proche donnent deux
    vecteurs proches. C'est ce qui permet de chercher « par le sens » (voiture ≈ automobile).

    Quoi faire :
      1. Envoyer les textes par paquets de 8 (un livre entier d'un coup serait trop gros) :
         requests.post(EMBEDDING_URL, json={"input": paquet})
      2. La réponse : reponse.json()["data"] est une liste ; chaque élément a un champ "embedding".
      3. Pour chaque vecteur : garder les DIMENSIONS premiers nombres, puis le renormaliser
         (diviser chaque nombre par la longueur du vecteur, math.sqrt(somme des carrés)).
         Pourquoi : avec le grand modèle (2560 nombres), on n'en garde que 1536. Qwen3-Embedding est
         entraîné pour que le début du vecteur garde l'essentiel du sens ; un vecteur plus court prend
         moins de place et la recherche va plus vite. Avec le petit modèle, on garde ses 1024 nombres.
    Renvoyer la liste des vecteurs, dans le même ordre que les textes.
    """
    vecteurs = []
    for debut in range(0, len(textes), 8):
        paquet = textes[debut:debut + 8]
        reponse = requests.post(EMBEDDING_URL, json={"input": paquet}, timeout=600)
        reponse.raise_for_status()
        for element in reponse.json()["data"]:
            vecteur = element["embedding"][:DIMENSIONS]
            longueur = math.sqrt(sum(x * x for x in vecteur))
            vecteurs.append([x / longueur for x in vecteur])
    return vecteurs


def vecteurs_bm25(textes: list[str]) -> list[models.SparseVector]:
    """Étape 3 — VECTEURS SPARSE (BM25). À CODER.

    Pourquoi : l'embedding comprend le sens, mais rate parfois les mots exacts (un nom propre,
    une date, un nombre). BM25 fait l'inverse : il retrouve les passages qui contiennent les
    mots de la question. On utilisera les deux ensemble : c'est la recherche HYBRIDE.

    Quoi faire :
      1. vecteurs = list(bm25.embed(textes))
      2. Chaque vecteur v a des v.indices (les mots, numérotés) et des v.values (leur poids).
      3. Renvoyer [models.SparseVector(indices=v.indices.tolist(), values=v.values.tolist()) ...]
         (.tolist() transforme les tableaux numpy en listes Python, ce que Qdrant attend).
    """
    vecteurs = list(bm25.embed(textes))
    return [models.SparseVector(indices=v.indices.tolist(), values=v.values.tolist()) for v in vecteurs]


def ranger(chunks: list[str]) -> None:
    """Étape 4 — RANGER DANS QDRANT. À CODER.

    Pourquoi : Qdrant est une base de données vectorielle. Elle retrouve en quelques
    millisecondes les vecteurs les plus proches d'un vecteur donné, parmi des milliers.

    Quoi faire :
      1. Si la collection existe déjà, la supprimer (pour repartir propre) :
         if client.collection_exists(COLLECTION): client.delete_collection(COLLECTION)
      2. La créer avec DEUX vecteurs par point :
         client.create_collection(
             collection_name=COLLECTION,
             vectors_config={"dense": models.VectorParams(size=DIMENSIONS, distance=models.Distance.COSINE)},
             sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
         )
         (IDF : Qdrant calcule lui-même si un mot est rare dans le livre ; un mot rare compte plus.)
      3. Par paquets de 32 chunks : calculer embedding_dense(paquet) et vecteurs_bm25(paquet),
         puis client.upsert(collection_name=COLLECTION, points=[...]) avec, pour chaque chunk :
         models.PointStruct(id=numero, vector={"dense": ..., "bm25": ...}, payload={"texte": chunk})
      4. Afficher la progression (le livre fait plusieurs centaines de chunks).
    Vérifier ensuite dans l'interface : http://localhost:6333/dashboard
    """
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config={"dense": models.VectorParams(size=DIMENSIONS, distance=models.Distance.COSINE)},
        sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    for debut in range(0, len(chunks), 32):
        paquet = chunks[debut:debut + 32]
        denses = embedding_dense(paquet)
        sparses = vecteurs_bm25(paquet)
        client.upsert(collection_name=COLLECTION, points=[
            models.PointStruct(id=debut + i, vector={"dense": dense, "bm25": sparse}, payload={"texte": chunk})
            for i, (chunk, dense, sparse) in enumerate(zip(paquet, denses, sparses))
        ])
        print(f"{debut + len(paquet)}/{len(chunks)} chunks rangés", flush=True)


# =============================================================================================
# PHASE B — LA QUESTION : refaite à chaque question (étapes 5 à 8)
# =============================================================================================

def rechercher(question: str) -> list[int]:
    """Étape 5 — RECHERCHE HYBRIDE : 20 RÉSULTATS. À CODER.

    Pourquoi : on lance deux recherches (par le sens et par les mots), puis Qdrant fusionne les
    deux classements (fusion RRF : un chunk bien classé dans les deux listes monte en tête).
    On en prend N_RECHERCHE (20) : on les triera finement à l'étape 7. Plus on en prend, plus on a de
    chances d'avoir la bonne réponse, mais plus le reranking est long.

    Quoi faire :
      1. Vecteur dense de la question : embedding_dense([INSTRUCTION + question])[0]
      2. Vecteur BM25 de la question : q = list(bm25.query_embed(question))[0], puis
         models.SparseVector(indices=q.indices.tolist(), values=q.values.tolist())
      3. resultat = client.query_points(
             collection_name=COLLECTION,
             prefetch=[models.Prefetch(query=vecteur_dense, using="dense", limit=N_RECHERCHE),
                       models.Prefetch(query=vecteur_bm25, using="bm25", limit=N_RECHERCHE)],
             query=models.FusionQuery(fusion=models.Fusion.RRF),
             limit=N_RECHERCHE,
         )
      4. Renvoyer les numéros des chunks trouvés : [point.id for point in resultat.points]
    """
    vecteur_dense = embedding_dense([INSTRUCTION + question])[0]
    q = next(iter(bm25.query_embed(question)))   # un seul vecteur : celui de la question
    vecteur_bm25 = models.SparseVector(indices=q.indices.tolist(), values=q.values.tolist())
    resultat = client.query_points(
        collection_name=COLLECTION,
        prefetch=[models.Prefetch(query=vecteur_dense, using="dense", limit=N_RECHERCHE),
                  models.Prefetch(query=vecteur_bm25, using="bm25", limit=N_RECHERCHE)],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=N_RECHERCHE,
    )
    return [point.id for point in resultat.points]


def ajouter_voisins(numeros: list[int]) -> list[str]:
    """Étape 6 — AJOUTER LES VOISINS. À CODER.

    Pourquoi : un chunk seul manque souvent de contexte (le début de la scène, la suite de la
    phrase). On lui recolle le chunk d'avant et celui d'après.

    Quoi faire, pour chaque numéro n :
      1. points = client.retrieve(collection_name=COLLECTION, ids=[n - 1, n, n + 1])
         (attention : pas de n - 1 pour le chunk 0)
      2. Les trier par point.id, puis les recoller : "\n".join(point.payload["texte"] ...)
    Renvoyer un passage par numéro, dans le même ordre : 20 passages.
    """
    passages = []
    for n in numeros:
        ids = [n - 1, n, n + 1] if n > 0 else [n, n + 1]
        points = client.retrieve(collection_name=COLLECTION, ids=ids)   # n + 1 absent après le dernier chunk
        passages.append("\n".join(point.payload["texte"] for point in sorted(points, key=lambda p: p.id)))
    return passages


def reranker(question: str, passages: list[str]) -> list[str]:
    """Étape 7 — RERANKING : GARDER LES 5 MEILLEURS. À CODER.

    Pourquoi : la recherche est rapide mais grossière. Le reranker relit la question ET chaque
    passage ensemble, et donne un score de pertinence (de 0 à 1) : c'est lent, mais précis.

    Quoi faire :
      1. reponse = requests.post(RERANK_URL, json={"query": question, "documents": passages})
      2. reponse.json()["results"] : pour chaque passage, son "index" dans votre liste
         et son "relevance_score".
      3. Trier du plus haut score au plus bas, et renvoyer les N_FINAL meilleurs passages
         (passages[resultat["index"]]).
    """
    reponse = requests.post(RERANK_URL, json={"query": question, "documents": passages}, timeout=1800)
    reponse.raise_for_status()
    resultats = sorted(reponse.json()["results"], key=lambda r: r["relevance_score"], reverse=True)
    return [passages[r["index"]] for r in resultats[:N_FINAL]]


def repondre(question: str, passages: list[str]) -> str:
    """Étape 8 — LE LLM RÉPOND. À CODER.

    Pourquoi : l'embedding et le reranker TROUVENT les bons passages, mais ne savent pas écrire.
    Le LLM lit les 5 passages et rédige la réponse. On lui interdit d'inventer : il doit citer
    ses passages, ou dire que la réponse n'est pas dans le livre.

    Quoi faire :
      1. Numéroter les passages : "[1] texte...\n\n[2] texte..." etc.
      2. requests.post(LLM_URL, json={
             "messages": [
                 {"role": "system", "content": "Réponds uniquement à partir des passages fournis, "
                  "cite leurs numéros [1], [2]... Si la réponse n'y est pas, dis : Pas dans le livre."},
                 {"role": "user", "content": f"Passages :\n{passages_numerotes}\n\nQuestion : {question}"},
             ],
             "temperature": 0.2,   # peu de hasard : on veut une réponse fidèle aux passages
         })
      3. Renvoyer reponse.json()["choices"][0]["message"]["content"]
    """
    passages_numerotes = "\n\n".join(f"[{i}] {passage}" for i, passage in enumerate(passages, start=1))
    reponse = requests.post(LLM_URL, timeout=1800, json={
        "messages": [
            {"role": "system", "content": "Réponds uniquement à partir des passages fournis, "
             "cite leurs numéros [1], [2]... Si la réponse n'y est pas, dis : Pas dans le livre."},
            {"role": "user", "content": f"Passages :\n{passages_numerotes}\n\nQuestion : {question}"},
        ],
        "temperature": 0.2,
    })
    reponse.raise_for_status()
    return reponse.json()["choices"][0]["message"]["content"]


# =============================================================================================
# Rien à modifier en dessous : c'est ce qui enchaîne vos fonctions
# =============================================================================================

def indexer(fichier: str) -> None:
    chunks = decouper(fichier)
    print(f"{len(chunks)} chunks")
    ranger(chunks)


def demander(question: str) -> None:
    numeros = rechercher(question)               # 20 numéros de chunks
    passages = ajouter_voisins(numeros)          # 20 passages de 3 chunks
    meilleurs = reranker(question, passages)     # les 5 meilleurs
    print(repondre(question, meilleurs))         # la réponse du LLM


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("indexer", "demander"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "indexer":
        indexer(sys.argv[2])
    else:
        demander(sys.argv[2])
