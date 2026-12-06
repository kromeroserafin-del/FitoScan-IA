"""Normalización de texto compartida por el entrenamiento y la inferencia del clasificador de intenciones."""
import unicodedata


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes."""
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn").strip()
