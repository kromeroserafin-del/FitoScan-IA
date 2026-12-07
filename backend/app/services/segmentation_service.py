"""Segmentación supervisada del fondo, tejido visible y lesiones."""
import hashlib
import logging
import re
import threading
import unicodedata
from pathlib import Path

import cv2
import numpy as np

from app.services.cnn_service import directorio_modelos, leer_json
from app.services.image_processing import colores_foliares

logger = logging.getLogger("fitoscan.segmentacion")

ARCHIVO_MODELO = "disease_segmentation.keras"
ARCHIVO_ONNX = "disease_segmentation.onnx"
ARCHIVO_METADATOS = "segmentation_metadata.json"
METODO_UNET = "unet"
METODO_HEURISTICA = "heuristica_color"
LADO_MAX_VISUAL = 512

_lock = threading.Lock()
_inferencia = threading.Lock()
_cache: dict = {"intentado": False, "modelo": None, "meta": None, "error": None}


def _artefactos() -> tuple[Path | None, dict | None, str | None]:
    d = directorio_modelos()
    keras, onnx = d / ARCHIVO_MODELO, d / ARCHIVO_ONNX
    if not keras.is_file() and not onnx.is_file():
        return None, None, "modelo_no_entrenado"
    try:
        meta = leer_json(d / ARCHIVO_METADATOS)
    except (ValueError, OSError):
        return None, None, "metadatos_invalidos"
    if (not isinstance(meta, dict) or meta.get("clases") != ["fondo", "tejido_sin_lesion", "lesion"]
            or not isinstance(meta.get("image_size"), int) or meta["image_size"] < 16
            or not meta.get("version") or not meta.get("metricas_test")
            or not isinstance(meta.get("plantas_validadas"), list) or not meta["plantas_validadas"]
            or not all(isinstance(nombre, str) and nombre.strip() for nombre in meta["plantas_validadas"])):
        return None, None, "metadatos_invalidos"
    ruta = onnx if meta.get("onnx_sha256") and onnx.is_file() else keras
    if not ruta.is_file():
        return None, None, "artefacto_incompleto"
    return ruta, meta, None


class _ModeloOnnx:
    def __init__(self, ruta: Path, size: int):
        import onnxruntime as ort

        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = 1
        opciones.inter_op_num_threads = 1
        opciones.enable_cpu_mem_arena = False
        self.sesion = ort.InferenceSession(str(ruta), opciones, providers=["CPUExecutionProvider"])
        entrada, = self.sesion.get_inputs()
        salida, = self.sesion.get_outputs()
        geometria = [1, size, size, 3]
        if any(t.shape != geometria or t.type != "tensor(float)" for t in (entrada, salida)):
            raise ValueError("Geometría o tipo de entrada o salida incompatible")
        self.entrada = entrada.name

    def predict(self, imagen: np.ndarray, *, verbose: int) -> np.ndarray:
        return self.sesion.run(None, {self.entrada: imagen})[0]


def _cargar_unet(ruta: Path, meta: dict) -> None:
    """Carga únicamente pesos con un contrato de tejido y lesión evaluado."""
    with _lock:
        if _cache["intentado"]:
            return
        _cache["intentado"] = True
        try:
            size = meta["image_size"]
            if ruta.suffix == ".onnx":
                if hashlib.sha256(ruta.read_bytes()).hexdigest() != meta["onnx_sha256"]:
                    raise ValueError("El artefacto ONNX no corresponde a la versión declarada")
                modelo = _ModeloOnnx(ruta, size)
            else:
                import tensorflow as tf

                modelo = tf.keras.models.load_model(ruta, compile=False)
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
    ruta, meta, error = _artefactos()
    meta = meta or {}
    cargado = _cache["modelo"] is not None
    error = _cache["error"] or error
    disponible = ruta is not None and not error
    return {
        "modelo_disponible": disponible,
        "modelo_cargado": cargado,
        "motor": ruta.suffix[1:] if disponible else None,
        "metodo_activo": METODO_UNET if disponible else None,
        "version_modelo": meta.get("version") if disponible else None,
        "plantas_validadas": meta.get("plantas_validadas", []) if disponible else [],
        "alcance": meta.get("uso_local") if disponible else None,
        "pendiente_de_entrenamiento": error == "modelo_no_entrenado",
        "motivo": error,
        "metricas_test": meta.get("metricas_test") if disponible else None,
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


def resaltar_color(imagen_bgr: np.ndarray) -> dict | None:
    """Resalta coloraciones rodeadas de verde sin estimar área ni diagnosticar lesiones."""
    alto, ancho = imagen_bgr.shape[:2]
    escala = min(1.0, LADO_MAX_VISUAL / max(alto, ancho))
    reducida = cv2.resize(imagen_bgr, (max(1, round(ancho * escala)), max(1, round(alto * escala))),
                          interpolation=cv2.INTER_AREA)
    verde, anomalo = colores_foliares(reducida)
    if cv2.countNonZero(verde) < max(32, verde.size * .03):
        return None
    lado = max(5, round(max(reducida.shape[:2]) * .07) | 1)
    entorno = cv2.morphologyEx(verde, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (lado, lado)))
    zonas = cv2.bitwise_and(anomalo, entorno)
    zonas = cv2.morphologyEx(zonas, cv2.MORPH_OPEN, np.ones((3, 3), dtype="uint8"))
    if not cv2.countNonZero(zonas):
        return None
    overlay, _ = _visuales(reducida, zonas)
    return {"metodo": METODO_HEURISTICA, "area_afectada": None, "version_modelo": None, "overlay_png": overlay}


def clases_semanticas(probabilidades: np.ndarray, umbral_lesion: float = 0.0) -> np.ndarray:
    clases = probabilidades.argmax(axis=-1).astype("uint8")
    descartar = (clases == 2) & (probabilidades[..., 2] < umbral_lesion)
    clases[descartar] = probabilidades[descartar, :2].argmax(axis=-1)
    return clases


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", sin_tildes))


def _nombres_de_planta(nombre: str) -> set[str]:
    def normalizar(nombre: str) -> str:
        etiqueta = _normalizar(nombre)
        if etiqueta in {"malus domestica borkh", "malus x domestica", "malus x domestica borkh"}:
            return "malus domestica"
        return etiqueta

    simple = {normalizar(nombre)}
    nombres = re.fullmatch(r"([^()]+)\(([^()]+)\)\s*", nombre)
    if nombres:
        etiquetas = {normalizar(nombres[1]), normalizar(nombres[2])}
        if "malus domestica" in etiquetas and etiquetas <= {"malus domestica", "manzano", "manzana", "apple"}:
            simple.add("malus domestica")
    return simple


def segmentar(imagen_bgr: np.ndarray, planta: str | None = None, enfermedad: str | None = None,
              nombre_cientifico: str | None = None) -> dict | None:
    return evaluar(imagen_bgr, planta, enfermedad, nombre_cientifico)[0]


def evaluar(imagen_bgr: np.ndarray, planta: str | None, enfermedad: str | None,
            nombre_cientifico: str | None) -> tuple[dict | None, str | None]:
    """Devuelve la segmentación válida o el motivo por el que se omitió."""
    ruta, meta, _ = _artefactos() if not _cache["meta"] else (None, _cache["meta"], None)
    if not meta:
        return None, "modelo_no_disponible"
    if not planta:
        return None, "diagnostico_no_concluyente"
    admitidas = {_normalizar(nombre) for nombre in meta["plantas_validadas"]}
    cultivos = _nombres_de_planta(planta) & admitidas
    if nombre_cientifico:
        # Un nombre científico explícito y fuera del dominio debe prevalecer sobre un nombre común ambiguo.
        cultivos = _nombres_de_planta(nombre_cientifico) & admitidas
    if not cultivos:
        return None, "fuera_de_dominio"
    dominio = meta.get("diagnosticos_validados")
    if dominio:
        diagnostico = _normalizar(enfermedad or "")
        if not any(diagnostico == _normalizar(nombre) for cultivo in cultivos for nombre in dominio.get(cultivo, [])):
            return None, "fuera_de_dominio"
    if ruta is not None:
        _cargar_unet(ruta, meta)
    modelo = _cache["modelo"]
    if modelo is None:
        return None, "modelo_no_disponible"
    size = meta["image_size"]
    alto, ancho = imagen_bgr.shape[:2]
    escala = size / max(alto, ancho)
    h, w = max(1, round(alto * escala)), max(1, round(ancho * escala))
    superior, izquierda = (size - h) // 2, (size - w) // 2
    base = np.zeros((size, size, 3), dtype="uint8")
    base[superior:superior + h, izquierda:izquierda + w] = cv2.resize(imagen_bgr, (w, h), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(base, cv2.COLOR_BGR2RGB)
    with _inferencia:
        prob = modelo.predict(rgb.astype("float32")[None], verbose=0)[0]
    if not np.isfinite(prob).all():
        return None, "error_de_inferencia"
    clases = clases_semanticas(prob, float(meta.get("umbral_lesion", 0.0)))
    clases = clases[superior:superior + h, izquierda:izquierda + w]
    lesion = clases == 2
    area = porcentaje_afectado(lesion, clases > 0)
    if area is None:
        return None, "sin_tejido"
    overlay_png, mascara_png = _visuales(imagen_bgr, lesion.astype("uint8"))
    return {"metodo": METODO_UNET, "version_modelo": meta["version"], "area_afectada": area,
            "mascara_png": mascara_png, "overlay_png": overlay_png}, None
