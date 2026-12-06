"""Segmentación supervisada del fondo, tejido visible y lesiones."""
import logging
import threading
import unicodedata
from pathlib import Path

import cv2
import numpy as np

from app.services.cnn_service import directorio_modelos, leer_json

logger = logging.getLogger("fitoscan.segmentacion")

ARCHIVO_MODELO = "disease_segmentation.keras"
ARCHIVO_METADATOS = "segmentation_metadata.json"
METODO_UNET = "unet"
METODO_HEURISTICA = "heuristica_color"
LADO_MAX_VISUAL = 512

_lock = threading.Lock()
_cache: dict = {"intentado": False, "modelo": None, "meta": None, "error": None}


def _leer_meta(ruta: Path) -> dict | None:
    try:
        return leer_json(ruta)
    except Exception:  # noqa: BLE001 - metadatos ausentes o corruptos equivalen a modelo no disponible
        return None


def _cargar_unet() -> None:
    """Carga únicamente pesos con un contrato de tejido y lesión evaluado."""
    with _lock:
        if _cache["intentado"]:
            return
        _cache["intentado"] = True
        d = directorio_modelos()
        ruta, meta = d / ARCHIVO_MODELO, _leer_meta(d / ARCHIVO_METADATOS)
        if not ruta.is_file():
            _cache["error"] = "modelo_no_entrenado"
            return
        if (not meta or meta.get("clases") != ["fondo", "tejido_sin_lesion", "lesion"]
                or not isinstance(meta.get("image_size"), int) or meta["image_size"] < 16
                or not meta.get("version") or not meta.get("metricas_test")
                or not isinstance(meta.get("plantas_validadas"), list) or not meta["plantas_validadas"]
                or not all(isinstance(nombre, str) and nombre.strip() for nombre in meta["plantas_validadas"])):
            _cache["error"] = "metadatos_invalidos"
            return
        try:
            import tensorflow as tf

            modelo = tf.keras.models.load_model(ruta, compile=False)
            size = meta["image_size"]
            if modelo.input_shape[1:] != (size, size, 3) or modelo.output_shape[1:] != (size, size, 3):
                raise ValueError("Geometría de entrada o salida incompatible")
            _cache["modelo"] = modelo
            _cache["meta"] = meta
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo cargar el modelo de segmentación: %s", exc)
            _cache["error"] = "error_de_carga"


def reiniciar_cache() -> None:
    with _lock:
        _cache.update(intentado=False, modelo=None, meta=None, error=None)


def estado() -> dict:
    _cargar_unet()
    meta = _cache["meta"] or {}
    cargado = _cache["modelo"] is not None
    return {
        "modelo_disponible": cargado,
        "metodo_activo": METODO_UNET if cargado else None,
        "version_modelo": meta.get("version") if cargado else None,
        "plantas_validadas": meta.get("plantas_validadas", []) if cargado else [],
        "alcance": meta.get("uso_local") if cargado else None,
        "pendiente_de_entrenamiento": not cargado and _cache["error"] == "modelo_no_entrenado",
        "motivo": None if cargado else _cache["error"],
        "metricas_test": meta.get("metricas_test") if cargado else None,
    }


def porcentaje_afectado(mascara_lesion: np.ndarray, mascara_tejido: np.ndarray) -> float | None:
    tejido = mascara_tejido.astype(bool)
    total = int(tejido.sum())
    if not total:
        return None
    lesion = mascara_lesion.astype(bool) & tejido
    return round(100.0 * int(lesion.sum()) / total, 2)


def _visuales(imagen_bgr: np.ndarray, mascara: np.ndarray) -> tuple[bytes, bytes]:
    """(overlay PNG, máscara PNG) a un tamaño acotado; la máscara es 0/255."""
    alto, ancho = imagen_bgr.shape[:2]
    escala = min(1.0, LADO_MAX_VISUAL / max(alto, ancho))
    tam = (max(1, round(ancho * escala)), max(1, round(alto * escala)))
    base = cv2.resize(imagen_bgr, tam, interpolation=cv2.INTER_AREA)
    m = cv2.resize(mascara, tam, interpolation=cv2.INTER_NEAREST).astype(bool)
    overlay = base.copy()
    overlay[m] = (0.45 * base[m] + 0.55 * np.array([0, 0, 255])).astype("uint8")
    contornos, _ = cv2.findContours(m.astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(overlay, contornos, -1, (0, 0, 255), 1)
    ok1, png_overlay = cv2.imencode(".png", overlay)
    ok2, png_mascara = cv2.imencode(".png", m.astype("uint8") * 255)
    if not (ok1 and ok2):
        raise ValueError("No se pudo codificar la máscara")
    return png_overlay.tobytes(), png_mascara.tobytes()


def clases_semanticas(probabilidades: np.ndarray, umbral_lesion: float = 0.0) -> np.ndarray:
    clases = probabilidades.argmax(axis=-1).astype("uint8")
    descartar = (clases == 2) & (probabilidades[..., 2] < umbral_lesion)
    clases[descartar] = probabilidades[descartar, :2].argmax(axis=-1)
    return clases


def _normalizar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold()) if not unicodedata.combining(c)).strip()


def segmentar(imagen_bgr: np.ndarray, planta: str | None = None, enfermedad: str | None = None) -> dict | None:
    """Segmenta únicamente imágenes del dominio validado del modelo cargado."""
    _cargar_unet()
    if _cache["modelo"] is None or not planta:
        return None
    meta = _cache["meta"]
    admitidas = {_normalizar(nombre) for nombre in meta["plantas_validadas"]}
    cultivo = _normalizar(planta)
    if cultivo not in admitidas:
        return None
    dominio = meta.get("diagnosticos_validados")
    if dominio:
        nombres = dominio.get(cultivo, [])
        if not any(_normalizar(nombre) in _normalizar(enfermedad or "") for nombre in nombres):
            return None
    size = meta["image_size"]
    alto, ancho = imagen_bgr.shape[:2]
    escala = size / max(alto, ancho)
    h, w = max(1, round(alto * escala)), max(1, round(ancho * escala))
    superior, izquierda = (size - h) // 2, (size - w) // 2
    base = np.zeros((size, size, 3), dtype="uint8")
    base[superior:superior + h, izquierda:izquierda + w] = cv2.resize(imagen_bgr, (w, h), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(base, cv2.COLOR_BGR2RGB)
    prob = _cache["modelo"].predict(rgb.astype("float32")[None], verbose=0)[0]
    if not np.isfinite(prob).all():
        return None
    clases = clases_semanticas(prob, float(meta.get("umbral_lesion", 0.0)))
    clases = clases[superior:superior + h, izquierda:izquierda + w]
    clases = cv2.resize(clases, (ancho, alto), interpolation=cv2.INTER_NEAREST)
    lesion = clases == 2
    area = porcentaje_afectado(lesion, clases > 0)
    if area is None:
        return None
    overlay_png, mascara_png = _visuales(imagen_bgr, lesion.astype("uint8"))
    return {"metodo": METODO_UNET, "version_modelo": meta["version"], "area_afectada": area,
            "mascara_png": mascara_png, "overlay_png": overlay_png}
