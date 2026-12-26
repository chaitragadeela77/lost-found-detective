"""Multimodal 768-dimensional embeddings using Gemini (EMBED_MODEL env var)."""

from google import genai
from google.genai import types

from app.config import Settings
from app.matching_config import EMBEDDING_DIMENSIONS
from app.services.gemini_retry import call_with_backoff


def _get_client(settings: Settings) -> genai.Client | None:
    if not settings.gemini_api_key:
        return None
    key = settings.gemini_api_key.get_secret_value().strip()
    if not key or key == "replace_me":
        return None
    return genai.Client(api_key=key)


def generate_text_embedding(text: str, settings: Settings) -> list[float] | None:
    """Generate a 768-dimensional text embedding via settings.embed_model."""
    cleaned = text.strip()
    if not cleaned:
        return None
    client = _get_client(settings)
    if not client:
        return None

    def _call() -> list[float]:
        resp = client.models.embed_content(
            model=settings.embed_model,
            contents=cleaned,
            config=types.EmbedContentConfig(
                output_dimensionality=EMBEDDING_DIMENSIONS,
                task_type="RETRIEVAL_DOCUMENT",
            ),
        )
        return list(resp.embeddings[0].values)

    return call_with_backoff(_call)


def generate_image_embedding(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
) -> list[float] | None:
    """Generate a 768-dimensional image embedding via settings.embed_model."""
    if not image_bytes:
        return None
    client = _get_client(settings)
    if not client:
        return None

    def _call() -> list[float]:
        resp = client.models.embed_content(
            model=settings.embed_model,
            contents=[types.Part.from_bytes(data=image_bytes, mime_type=mime_type)],
            config=types.EmbedContentConfig(
                output_dimensionality=EMBEDDING_DIMENSIONS,
                task_type="RETRIEVAL_DOCUMENT",
            ),
        )
        return list(resp.embeddings[0].values)

    return call_with_backoff(_call)
