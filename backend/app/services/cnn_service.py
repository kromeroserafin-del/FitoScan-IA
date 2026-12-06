"""
Servicio de visión artificial de FitoScan (TensorFlow/Keras + OpenCV).

Usa DOS clasificadores entrenados con transfer learning (ver ml/train.py):
  - plant_classifier.keras    -> especie vegetal
  - disease_classifier.keras  -> enfermedad (o "Sana")
Las clases, nombres científicos y la versión del modelo se leen de archivos JSON junto a los
modelos (settings.MODELS_DIR); NINGUNA clase está escrita en el código.

Modos de carga (por prioridad):
  1. "dual":   plant_classifier.keras + disease_classifier.keras (modelos nuevos).
  2. "legacy": CNN_MODEL_PATH (plant_disease_cnn.h5) + su archivo de clases <nombre>_classes.json,
               un único modelo cuyas clases son pares planta/enfermedad. Es temporal.
  3. "no_disponible".

Este servicio NUNCA simula resultados: si no hay modelo lanza `ModeloNoDisponible`.
Aquí solo se calculan probabilidades; la aplicación de umbrales de confianza y la gravedad
están en `diagnosis_service`.
"""
import json
import logging
import threading
from pathlib import Path

import numpy as np

from app.core.config import settings
from app.services.image_processing import (
    detectar_area_foliar,
    evaluar_calidad,
    leer_imagen_desde_bytes,
    preprocesar_para_cnn,
)

logger = logging.getLogger("fitoscan.cnn")

ARCHIVO_MODELO_PLANTA = "plant_classifier.keras"
ARCHIVO_MODELO_ENFERMEDAD = "disease_classifier.keras"
ARCHIVO_CLASES_PLANTA = "plant_classes.json"
ARCHIVO_CLASES_ENFERMEDAD = "disease_classes.json"
ARCHIVO_VERSION = "model_version.json"
ARCHIVO_CONOCIMIENTO = "disease_knowledge.json"

# Etiquetas del dataset que significan "sin enfermedad" (comparación sin mayúsculas).
ETIQUETAS_SANAS = {"sana", "sano", "saludable", "planta sana", "planta saludable", "healthy"}


# Mensaje para el usuario final; el detalle técnico solo se escribe en el log del backend.
MENSAJE_NO_DISPONIBLE = (
    "El módulo de diagnóstico se encuentra temporalmente en preparación. "
    "Inténtalo nuevamente más adelante."
)

MODO_DUAL, MODO_LEGACY, MODO_NO_DISPONIBLE = "dual", "legacy", "no_disponible"


class ModeloNoDisponible(Exception):
    """No hay modelos utilizables. `str(err)` es apto para el usuario; el detalle va al log."""

    def __init__(self, detalle_tecnico: str = "") -> None:
        super().__init__(MENSAJE_NO_DISPONIBLE)
        self.detalle_tecnico = detalle_tecnico


def es_etiqueta_sana(enfermedad: str) -> bool:
    return enfermedad.strip().lower() in ETIQUETAS_SANAS


BACKEND_DIR = Path(__file__).resolve().parents[2]  # .../backend, independiente del directorio de ejecución


def _absoluta(ruta_configurada: str) -> Path:
    ruta = Path(ruta_configurada)
    return ruta if ruta.is_absolute() else (BACKEND_DIR / ruta).resolve()


def directorio_modelos() -> Path:
    return _absoluta(settings.MODELS_DIR)


def ruta_modelo_legacy() -> Path:
    return _absoluta(settings.CNN_MODEL_PATH)


def _normalizar_clases_legacy(datos) -> list[dict]:
    """Acepta ["Planta___Enfermedad", ...] o [{"planta","nombre_cientifico","enfermedad"}, ...]."""
    clases = datos["clases"] if isinstance(datos, dict) else datos
    resultado = []
    for c in clases:
        if isinstance(c, str):
            planta, _, enfermedad = c.partition("___")
            c = {"planta": planta.replace("_", " "), "enfermedad": (enfermedad or "Sana").replace("_", " ")}
        resultado.append({
            "planta": str(c["planta"]).strip(),
            "nombre_cientifico": c.get("nombre_cientifico"),
            "enfermedad": str(c["enfermedad"]).strip(),
        })
    return resultado


def leer_json(ruta: Path):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def _top_k(probabilidades: np.ndarray, clases: list[str], k: int = 3) -> list[dict]:
    indices = np.argsort(probabilidades)[::-1][:k]
    return [{"nombre": clases[i], "confianza": round(float(probabilidades[i]), 4)} for i in indices]




class CNNService:
    """Carga perezosa de los modelos Keras (modo dual o legacy) y clasificación de imágenes."""

    def __init__(self, models_dir: Path | str | None = None, legacy_model_path: Path | str | None = None) -> None:
        self._models_dir = Path(models_dir) if models_dir else None
        self._legacy_model_path = Path(legacy_model_path) if legacy_model_path else None
        self._lock = threading.Lock()
        self._modo = MODO_NO_DISPONIBLE
        self._modelo_planta = None
        self._modelo_enfermedad = None
        self._modelo_legacy = None
        self._clases_planta: list[str] = []
        self._clases_enfermedad: list[str] = []
        self._clases_legacy: list[dict] = []
        self._legacy_normalizacion = "0-1"
        self._cientificos: dict[str, str] = {}
        self._version: dict = {}
        self._firma_cargada: tuple | None = None

    @property
    def models_dir(self) -> Path:
        return self._models_dir or directorio_modelos()

    @property
    def legacy_path(self) -> Path:
        if self._legacy_model_path:
            return self._legacy_model_path
        if self._models_dir:
            return self._models_dir / Path(settings.CNN_MODEL_PATH).name
        return ruta_modelo_legacy()

    @property
    def legacy_classes_path(self) -> Path:
        return self.legacy_path.with_name(f"{self.legacy_path.stem}_classes.json")

    def _archivos_dual(self) -> list[Path]:
        d = self.models_dir
        return [d / a for a in (ARCHIVO_MODELO_PLANTA, ARCHIVO_MODELO_ENFERMEDAD, ARCHIVO_CLASES_PLANTA,
                                ARCHIVO_CLASES_ENFERMEDAD, ARCHIVO_VERSION)]

    def _archivos_legacy(self) -> list[Path]:
        return [self.legacy_path, self.legacy_classes_path]

    def detectar_modo(self) -> str:
        """Prioridad: modelos nuevos > modelo legacy > no disponible. No carga TensorFlow."""
        if all(a.is_file() for a in self._archivos_dual()):
            return MODO_DUAL
        if self.legacy_path.is_file():
            if self.legacy_classes_path.is_file():
                return MODO_LEGACY
            logger.error(
                "Existe el modelo legacy %s pero falta su archivo de clases %s; no se puede interpretar su salida.",
                self.legacy_path, self.legacy_classes_path.name)
        return MODO_NO_DISPONIBLE

    def _firma(self, modo: str) -> tuple | None:
        if modo == MODO_NO_DISPONIBLE:
            return None
        archivos = self._archivos_dual() if modo == MODO_DUAL else self._archivos_legacy()
        return (modo, *(a.stat().st_mtime_ns for a in archivos))

    def modelos_disponibles(self) -> bool:
        return self.detectar_modo() != MODO_NO_DISPONIBLE

    def _cargar(self) -> str:
        """Carga (o recarga si cambió algún archivo) según la prioridad. Con el lock tomado."""
        modo = self.detectar_modo()
        if modo == MODO_NO_DISPONIBLE:
            self._informar_no_disponible()
            raise ModeloNoDisponible(
                f"No hay modelos de diagnóstico. Se buscó {self.models_dir} (plant_classifier.keras + "
                f"disease_classifier.keras) y el modelo legacy {self.legacy_path}. "
                "Prepara el dataset (backend/dataset/README.md) y ejecuta `python -m ml.train` desde backend/."
            )
        firma = self._firma(modo)
        if firma == self._firma_cargada:
            return modo

        import tensorflow as tf  # import perezoso: TensorFlow es pesado

        try:
            if modo == MODO_DUAL:
                self._cargar_dual(tf)
            else:
                self._cargar_legacy(tf)
        except ModeloNoDisponible:
            raise
        except Exception as err:  # archivo corrupto, versión de Keras incompatible, etc.
            logger.exception("No se pudieron cargar los modelos (modo %s)", modo)
            raise ModeloNoDisponible(f"Error al cargar los modelos ({modo}): {type(err).__name__}: {err}") from err

        self._modo = modo
        self._firma_cargada = firma
        return modo

    def _informar_no_disponible(self) -> None:
        """Imprime en la consola del backend (una sola vez) exactamente qué rutas se revisaron."""
        if getattr(self, "_aviso_impreso", False):
            return
        self._aviso_impreso = True
        lineas = ["[FitoScan] No se encontró ningún modelo entrenado.", "[FitoScan] Rutas revisadas:"]
        for a in [*self._archivos_dual(), *self._archivos_legacy()]:
            lineas.append(f"  [{'OK' if a.is_file() else 'NO EXISTE'}] {a}")
        lineas.append("[FitoScan] Entrena los modelos (python -m ml.train desde backend/) o copia aquí el .h5 legacy "
                      "con su archivo *_classes.json.")
        print("\n".join(lineas), flush=True)

    def precargar(self) -> None:
        """Se llama al iniciar: carga los modelos y deja constancia en consola (sin romper el arranque)."""
        print(f"[FitoScan] Archivo del servicio: {Path(__file__).resolve()}", flush=True)
        print(f"[FitoScan] Carpeta de modelos: {self.models_dir}", flush=True)
        encontrados = [p for ext in ("*.h5", "*.keras", "*.tflite") for p in sorted(self.models_dir.glob(ext))]
        print("[FitoScan] Modelos en la carpeta: " + (", ".join(p.name for p in encontrados) or "(ninguno)"), flush=True)
        try:
            with self._lock:
                modo = self._cargar()
        except ModeloNoDisponible as err:
            print("[FitoScan] Modo diagnóstico: NO DISPONIBLE", flush=True)
            logger.warning("Diagnóstico no disponible al iniciar: %s", err.detalle_tecnico)
            return
        print(f"[FitoScan] Modo diagnóstico: {'DUAL' if modo == MODO_DUAL else 'LEGACY'}", flush=True)

    def _cargar_dual(self, tf) -> None:
        d = self.models_dir
        plantas = leer_json(d / ARCHIVO_CLASES_PLANTA)
        enfermedades = leer_json(d / ARCHIVO_CLASES_ENFERMEDAD)
        modelo_planta = tf.keras.models.load_model(d / ARCHIVO_MODELO_PLANTA, compile=False)
        modelo_enfermedad = tf.keras.models.load_model(d / ARCHIVO_MODELO_ENFERMEDAD, compile=False)

        clases_planta = list(plantas["clases"])
        clases_enfermedad = list(enfermedades["clases"])
        if modelo_planta.output_shape[-1] != len(clases_planta) or \
                modelo_enfermedad.output_shape[-1] != len(clases_enfermedad):
            raise ModeloNoDisponible("Los archivos de clases no coinciden con los modelos guardados. Reentrena.")

        self._modelo_planta, self._modelo_enfermedad = modelo_planta, modelo_enfermedad
        self._modelo_legacy = None
        self._clases_planta, self._clases_enfermedad = clases_planta, clases_enfermedad
        self._cientificos = dict(plantas.get("nombres_cientificos", {}))
        self._version = leer_json(d / ARCHIVO_VERSION)
        print(f"[FitoScan] Modelos duales cargados:\n{d / ARCHIVO_MODELO_PLANTA}\n{d / ARCHIVO_MODELO_ENFERMEDAD}",
              flush=True)
        logger.info("Modelos NUEVOS cargados (modo dual): versión %s (%d plantas, %d enfermedades)",
                    self._version.get("version"), len(clases_planta), len(clases_enfermedad))

    def _cargar_legacy(self, tf) -> None:
        datos = leer_json(self.legacy_classes_path)
        clases = _normalizar_clases_legacy(datos)
        modelo = tf.keras.models.load_model(self.legacy_path, compile=False)
        if modelo.output_shape[-1] != len(clases):
            raise ModeloNoDisponible(
                f"El modelo legacy tiene {modelo.output_shape[-1]} salidas y {self.legacy_classes_path.name} "
                f"declara {len(clases)} clases.")
        entrada = modelo.input_shape
        size = int(entrada[1]) if entrada and len(entrada) == 4 and entrada[1] else settings.CNN_IMAGE_SIZE

        self._modelo_legacy = modelo
        self._modelo_planta = self._modelo_enfermedad = None
        self._clases_legacy = clases
        self._legacy_normalizacion = datos.get("preprocesado", "0-1") if isinstance(datos, dict) else "0-1"
        self._cientificos = {c["planta"]: c["nombre_cientifico"] for c in clases if c["nombre_cientifico"]}
        self._version = {
            "version": f"legacy-{self.legacy_path.stat().st_mtime_ns // 10**9}",
            "image_size": size,
            "pares_planta_enfermedad": [[c["planta"], c["enfermedad"]] for c in clases],
        }
        print(f"[FitoScan] Modelo diagnóstico cargado correctamente (legacy):\n{self.legacy_path}", flush=True)
        logger.warning("Usando el modelo LEGACY %s (temporal). Entrena los modelos nuevos con `python -m ml.train`.",
                       self.legacy_path)

    def estado(self) -> dict:
        """Información pública del modelo desplegado (sin cargar TensorFlow)."""
        modo = self.detectar_modo()
        base = {"disponible": modo != MODO_NO_DISPONIBLE, "modo": modo,
                "modelo_planta": modo == MODO_DUAL, "modelo_enfermedad": modo == MODO_DUAL,
                "version": None, "plantas": [], "enfermedades": [],
                "umbral_planta": settings.UMBRAL_PLANTA, "umbral_enfermedad": settings.UMBRAL_ENFERMEDAD}
        try:
            if modo == MODO_DUAL:
                d = self.models_dir
                version = leer_json(d / ARCHIVO_VERSION)
                base.update(version=version.get("version"), entrenado_en=version.get("entrenado_en"),
                            backbone=version.get("backbone"),
                            plantas=leer_json(d / ARCHIVO_CLASES_PLANTA)["clases"],
                            enfermedades=leer_json(d / ARCHIVO_CLASES_ENFERMEDAD)["clases"])
            elif modo == MODO_LEGACY:
                clases = _normalizar_clases_legacy(leer_json(self.legacy_classes_path))
                base.update(version="legacy", plantas=sorted({c["planta"] for c in clases}),
                            enfermedades=sorted({c["enfermedad"] for c in clases}))
        except (OSError, ValueError, KeyError) as err:
            logger.error("No se pudo leer la información del modelo: %s", err)
            base.update(disponible=False, modo=MODO_NO_DISPONIBLE, modelo_planta=False, modelo_enfermedad=False)
        return base

    def clasificar(self, contenido_imagen: bytes) -> dict:
        """Devuelve probabilidades crudas, sin aplicar umbrales."""
        imagen = leer_imagen_desde_bytes(contenido_imagen)  # ValueError si no es imagen
        avisos = evaluar_calidad(imagen)
        area_afectada = detectar_area_foliar(imagen)

        with self._lock:
            modo = self._cargar()
            size = int(self._version.get("image_size") or settings.CNN_IMAGE_SIZE)
            tensor = preprocesar_para_cnn(imagen, size)
            version = self._version
            if modo == MODO_DUAL:
                p_planta = self._modelo_planta.predict(tensor, verbose=0)[0]
                p_enfermedad = self._modelo_enfermedad.predict(tensor, verbose=0)[0]
                clases_p, clases_e = self._clases_planta, self._clases_enfermedad
                cientificos = self._cientificos
            else:
                entrada = tensor / 255.0 if self._legacy_normalizacion == "0-1" else tensor
                p_par = self._modelo_legacy.predict(entrada, verbose=0)[0]
                clases_par = self._clases_legacy
                cientificos = self._cientificos

        if modo == MODO_LEGACY:
            # El modelo antiguo clasifica pares (planta, enfermedad) con un solo softmax:
            # la probabilidad del par es la confianza tanto de la planta como de la enfermedad.
            i = int(np.argmax(p_par))
            conf = float(p_par[i])
            alternativas = [{"nombre": f"{clases_par[j]['planta']} / {clases_par[j]['enfermedad']}",
                             "confianza": round(float(p_par[j]), 4)} for j in np.argsort(p_par)[::-1][:3]]
            return {
                "modo": modo,
                "planta": clases_par[i]["planta"],
                "nombre_cientifico": cientificos.get(clases_par[i]["planta"]),
                "confianza_planta": conf,
                "enfermedad": clases_par[i]["enfermedad"],
                "confianza_enfermedad": conf,
                "alternativas_planta": alternativas,
                "alternativas_enfermedad": alternativas,
                "area_afectada": area_afectada,
                "avisos_calidad": avisos + ["Se usó el modelo anterior (temporal), que no separa planta y enfermedad."],
                "version_modelo": version.get("version"),
                "pares_entrenados": {tuple(p) for p in version.get("pares_planta_enfermedad", [])},
            }

        i_p, i_e = int(np.argmax(p_planta)), int(np.argmax(p_enfermedad))
        return {
            "modo": modo,
            "planta": clases_p[i_p],
            "nombre_cientifico": cientificos.get(clases_p[i_p]),
            "confianza_planta": float(p_planta[i_p]),
            "enfermedad": clases_e[i_e],
            "confianza_enfermedad": float(p_enfermedad[i_e]),
            "alternativas_planta": _top_k(p_planta, clases_p),
            "alternativas_enfermedad": _top_k(p_enfermedad, clases_e),
            "area_afectada": area_afectada,
            "avisos_calidad": avisos,
            "version_modelo": version.get("version"),
            "pares_entrenados": {tuple(p) for p in version.get("pares_planta_enfermedad", [])},
        }


cnn_service = CNNService()
