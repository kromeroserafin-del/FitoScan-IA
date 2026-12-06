"""
Clasificador local de intenciones de Flora (TF-IDF + Regresión Logística, scikit-learn + joblib).

Lee `intent_classifier.joblib` e `intent_metadata.json` de settings.MODELS_DIR. Si no existen o no se pueden
cargar, `clasificar` devuelve None y Flora funciona como antes (solo Gemini). No inventa intenciones.
"""
import logging
import threading

from app.core.config import settings
from app.services.cnn_service import directorio_modelos, leer_json

logger = logging.getLogger("fitoscan.intenciones")

ARCHIVO_MODELO = "intent_classifier.joblib"
ARCHIVO_METADATOS = "intent_metadata.json"
FUERA_DE_DOMINIO = "FUERA_DE_DOMINIO"

_lock = threading.Lock()
_cache: dict = {"intentado": False, "pipeline": None, "meta": None, "error": None}


def _cargar() -> None:
    with _lock:
        if _cache["intentado"]:
            return
        _cache["intentado"] = True
        ruta = directorio_modelos() / ARCHIVO_MODELO
        if not ruta.is_file():
            _cache["error"] = "modelo_no_entrenado"
            return
        try:
            import joblib

            _cache["pipeline"] = joblib.load(ruta)
            try:
                _cache["meta"] = leer_json(directorio_modelos() / ARCHIVO_METADATOS)
            except Exception:  # noqa: BLE001 - los metadatos son informativos
                _cache["meta"] = {}
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo cargar el clasificador de intenciones: %s", exc)
            _cache["error"] = "error_de_carga"


def reiniciar_cache() -> None:
    with _lock:
        _cache.update(intentado=False, pipeline=None, meta=None, error=None)


def disponible() -> bool:
    _cargar()
    return _cache["pipeline"] is not None


def estado() -> dict:
    _cargar()
    meta = _cache["meta"] or {}
    return {
        "disponible": _cache["pipeline"] is not None,
        "version": meta.get("version"),
        "metricas_holdout": meta.get("metricas_holdout"),
        "pendiente_de_entrenamiento": _cache["error"] == "modelo_no_entrenado",
        "umbral_intencion": settings.UMBRAL_INTENCION,
        "umbral_fuera_dominio": settings.UMBRAL_FUERA_DOMINIO,
    }


def clasificar(texto: str) -> dict | None:
    """{'intencion', 'confianza' (0-1)} o None si el modelo no está disponible o falla."""
    if not texto or not texto.strip():
        return None
    _cargar()
    pipeline = _cache["pipeline"]
    if pipeline is None:
        return None
    try:
        probabilidades = pipeline.predict_proba([texto])[0]
        i = int(probabilidades.argmax())
        return {"intencion": _nombre(i, pipeline), "confianza": round(float(probabilidades[i]), 4)}
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo al clasificar la intención: %s", exc)
        return None


def _nombre(indice_clase: int, pipeline) -> str:
    intenciones = (_cache["meta"] or {}).get("intenciones")
    if not intenciones:
        raise ValueError("Metadatos de intenciones ausentes")
    return intenciones[int(pipeline.classes_[indice_clase])]
