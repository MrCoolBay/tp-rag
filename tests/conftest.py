"""Tests sans Docker : rag.py est importé avec un faux modèle BM25 (pas de téléchargement)."""
import sys
from pathlib import Path

import fastembed

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FakeSparseTextEmbedding(fastembed.SparseTextEmbedding):
    """Comme fastembed.SparseTextEmbedding, sans télécharger le modèle Qdrant/bm25 à l'import de rag."""

    def __init__(self, *args, **kwargs):
        pass


fastembed.SparseTextEmbedding = FakeSparseTextEmbedding
