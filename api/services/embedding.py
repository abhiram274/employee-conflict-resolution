import logging
from typing import List
from sentence_transformers import SentenceTransformer
from api.config import settings

logger = logging.getLogger(__name__)

_model_instance: SentenceTransformer | None = None


def get_embedding_model() -> SentenceTransformer:
    global _model_instance
    if _model_instance is None:
        logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL_NAME}")
        try:
            _model_instance = SentenceTransformer(
                settings.EMBEDDING_MODEL_NAME,
                local_files_only=True,
            )
        except Exception:
            _model_instance = SentenceTransformer(settings.EMBEDDING_MODEL_NAME)
    return _model_instance


def embed_text(text: str) -> List[float]:
    """Generates a 384-dimensional embedding for a single string."""
    model = get_embedding_model()
    clean_text = text.replace("\n", " ").strip()
    embedding = model.encode(clean_text, normalize_embeddings=True)
    return embedding.tolist()


def embed_texts(texts: List[str]) -> List[List[float]]:
    """Generates 384-dimensional embeddings for multiple strings in batch."""
    if not texts:
        return []
    model = get_embedding_model()
    clean_texts = [t.replace("\n", " ").strip() for t in texts]
    embeddings = model.encode(clean_texts, normalize_embeddings=True, show_progress_bar=False)
    return embeddings.tolist()
