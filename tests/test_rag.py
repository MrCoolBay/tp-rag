"""Tests unitaires de rag.py : appels HTTP et Qdrant simulés, aucun service requis."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

import rag


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


@pytest.fixture
def fake_post(monkeypatch):
    """Remplace requests.post ; enregistre chaque appel et renvoie la réponse fournie par `handler`."""
    calls = []

    def install(handler):
        def post(url, json=None, timeout=None):
            calls.append({"url": url, "json": json})
            return FakeResponse(handler(json))

        monkeypatch.setattr(rag.requests, "post", post)
        return calls

    return install


# --- Étape 2 : troncature et renormalisation des vecteurs ------------------------------------

def test_embedding_dense_truncates_and_renormalizes(fake_post, monkeypatch):
    monkeypatch.setattr(rag, "DIMENSIONS", 4)
    calls = fake_post(lambda body: {"data": [{"embedding": [3.0, 0.0, 0.0, 4.0, 99.0, 99.0]} for _ in body["input"]]})

    vectors = rag.embedding_dense(["a", "b"])

    assert vectors == [[0.6, 0.0, 0.0, 0.8], [0.6, 0.0, 0.0, 0.8]]   # 99 coupés, norme 5 -> 1
    assert calls[0]["url"] == rag.EMBEDDING_URL


def test_embedding_dense_sends_batches_of_8_in_order(fake_post):
    calls = fake_post(lambda body: {"data": [{"embedding": [float(len(t)), 1.0]} for t in body["input"]]})
    texts = ["x" * i for i in range(1, 21)]

    vectors = rag.embedding_dense(texts)

    assert [len(c["json"]["input"]) for c in calls] == [8, 8, 4]
    assert len(vectors) == 20
    assert all(math.isclose(sum(x * x for x in v), 1.0) for v in vectors)
    assert vectors[0][0] < vectors[19][0]                              # l'ordre des textes est conservé


# --- Étape 3 : conversion des vecteurs BM25 -------------------------------------------------

def test_vecteurs_bm25_converts_numpy_to_lists(monkeypatch):
    fake = SimpleNamespace(indices=np.array([3, 7]), values=np.array([0.5, 1.5]))
    monkeypatch.setattr(rag, "bm25", SimpleNamespace(embed=lambda texts: iter([fake for _ in texts])))

    (vector,) = rag.vecteurs_bm25(["un chunk"])

    assert vector.indices == [3, 7] and vector.values == [0.5, 1.5]


# --- Étape 6 : les voisins -------------------------------------------------------------------

@pytest.fixture
def fake_qdrant(monkeypatch):
    """Faux client Qdrant : 5 chunks (0 à 4) ; retrieve renvoie les points dans le désordre."""
    calls = []

    def retrieve(collection_name, ids):
        calls.append(ids)
        found = [SimpleNamespace(id=i, payload={"texte": f"chunk{i}"}) for i in ids if 0 <= i <= 4]
        return list(reversed(found))

    monkeypatch.setattr(rag, "client", SimpleNamespace(retrieve=retrieve))
    return calls


def test_ajouter_voisins_glues_previous_and_next(fake_qdrant):
    assert rag.ajouter_voisins([2]) == ["chunk1\nchunk2\nchunk3"]
    assert fake_qdrant == [[1, 2, 3]]


def test_ajouter_voisins_no_previous_for_chunk_0(fake_qdrant):
    assert rag.ajouter_voisins([0]) == ["chunk0\nchunk1"]
    assert fake_qdrant == [[0, 1]]                                    # jamais d'identifiant -1


def test_ajouter_voisins_last_chunk_and_order(fake_qdrant):
    assert rag.ajouter_voisins([4, 0]) == ["chunk3\nchunk4", "chunk0\nchunk1"]


# --- Étape 7 : le tri du reranker ------------------------------------------------------------

def test_reranker_keeps_best_n_final_by_score(fake_post):
    passages = [f"p{i}" for i in range(7)]
    scores = [0.1, 0.9, 0.3, 0.8, 0.05, 0.7, 0.2]
    calls = fake_post(lambda body: {"results": [{"index": i, "relevance_score": s} for i, s in enumerate(scores)]})

    best = rag.reranker("question ?", passages)

    assert best == ["p1", "p3", "p5", "p2", "p6"]                     # 5 meilleurs, score décroissant
    assert calls[0]["json"] == {"query": "question ?", "documents": passages}


# --- Étape 8 : le format du prompt ----------------------------------------------------------

def test_repondre_numbers_passages_and_returns_content(fake_post):
    calls = fake_post(lambda body: {"choices": [{"message": {"content": "Quatre-vingts jours [1]."}}]})

    answer = rag.repondre("Combien de jours ?", ["premier", "second"])

    assert answer == "Quatre-vingts jours [1]."
    body = calls[0]["json"]
    system, user = body["messages"]
    assert system["role"] == "system" and "Pas dans le livre" in system["content"]
    assert user == {"role": "user",
                    "content": "Passages :\n[1] premier\n\n[2] second\n\nQuestion : Combien de jours ?"}
    assert body["temperature"] == 0.2
