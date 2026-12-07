"""
Orquestación del diagnóstico por imagen.

  imagen -> modelo de planta + modelo de enfermedad (CNN) -> umbrales de confianza
         -> (opcional) fallback visual externo SOLO para la especie -> gravedad
         -> explicación y recomendaciones (base de conocimiento + Flora)

Reglas de honestidad:
  - Si la confianza de la planta < UMBRAL_PLANTA y el fallback externo no ayuda -> "Planta no reconocida".
  - Si la confianza de la enfermedad < UMBRAL_ENFERMEDAD -> "Enfermedad no determinada".
  - Flora solo redacta texto sobre un diagnóstico ya decidido por el CNN; jamás se le pide identificar nada.
"""
import base64
import logging
from pathlib import Path

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.models.diagnosis import Diagnostico, Historial, Recomendacion, calcular_estado
from app.models.plant import Planta
from app.schemas.diagnosis import DiagnosticoOut, SegmentacionOut
from app.services.ai_service import ai_service
from app.services.cnn_service import (
    ARCHIVO_CONOCIMIENTO, ModeloNoDisponible, cnn_service, directorio_modelos, es_etiqueta_sana, leer_json,
)
from app.services.gemini_vision_service import GeminiVisionNoDisponible, diagnosticar_con_gemini_vision
from app.services import segmentation_service
from app.services.image_processing import leer_imagen_desde_bytes, preparar_para_vision
from app.services.plant_fallback_service import fallback_configurado, identificar_planta_externa

logger = logging.getLogger("fitoscan.diagnostico")

FUENTE_CNN = "cnn"
FUENTE_GEMINI = "gemini_vision"

PLANTA_NO_RECONOCIDA = "Planta no reconocida"
ENFERMEDAD_NO_DETERMINADA = "Enfermedad no determinada"
ESTADO_ENFERMA = "Enfermedad detectada"
ESTADO_SANA = "Planta sana"
ESTADO_NO_CONCLUYENTE = "Resultado no concluyente"

CONSEJOS_IMAGEN = [
    "Toma la foto con buena luz natural, sin sombras fuertes ni flash.",
    "Enfoca de cerca la hoja o la zona afectada, con la imagen nítida.",
    "Procura que la planta ocupe la mayor parte de la imagen, con fondo sencillo.",
]


def gravedad_por_area(area_afectada: float) -> str:
    if area_afectada >= 40:
        return "Alta"
    if area_afectada >= 15:
        return "Media"
    return "Baja"


def _cargar_conocimiento() -> dict:
    ruta: Path = (cnn_service.models_dir if cnn_service._models_dir else directorio_modelos()) / ARCHIVO_CONOCIMIENTO
    if not ruta.is_file():
        ruta = directorio_modelos() / ARCHIVO_CONOCIMIENTO
    try:
        return leer_json(ruta)
    except (OSError, ValueError):
        return {}


def _texto_base(enfermedad: str) -> dict:
    conocimiento = _cargar_conocimiento()
    por_nombre = {k.strip().lower(): v for k, v in conocimiento.items() if not k.startswith("_")}
    return por_nombre.get(enfermedad.strip().lower()) or conocimiento.get("_generico") or {
        "explicacion": "Consulta con un agrónomo para una evaluación detallada.",
        "recomendaciones": ["Consulta con un agrónomo para una evaluación detallada."],
    }


def decidir(raw: dict, externo: dict | None = None) -> dict:
    """
    Aplica los umbrales de confianza a las probabilidades crudas del CNN. Función pura (sin red ni
    base de datos): `raw` viene de CNNService.clasificar y `externo` del fallback visual (o None).
    """
    umbral_planta, umbral_enfermedad = settings.UMBRAL_PLANTA, settings.UMBRAL_ENFERMEDAD
    advertencias: list[str] = []

    if raw["confianza_planta"] >= umbral_planta:
        planta, cientifico = raw["planta"], raw["nombre_cientifico"]
        confianza_planta, fuente_planta = raw["confianza_planta"], "modelo_local"
    elif externo:
        planta, cientifico = externo["planta"], externo.get("nombre_cientifico")
        confianza_planta, fuente_planta = externo["confianza"], f"externo:{externo['proveedor']}"
        advertencias.append(
            "La especie fue identificada de forma tentativa por un servicio visual externo; "
            "el modelo local no la reconoce con suficiente confianza."
        )
    else:
        planta, cientifico = PLANTA_NO_RECONOCIDA, None
        confianza_planta, fuente_planta = raw["confianza_planta"], "ninguna"

    base = {
        "planta": planta,
        "nombre_cientifico": cientifico,
        "confianza_planta": round(confianza_planta, 4),
        "confianza_enfermedad": round(raw["confianza_enfermedad"], 4),
        "fuente_planta": fuente_planta,
        "area_afectada": raw["area_afectada"],
        "version_modelo": raw["version_modelo"],
        "advertencias": advertencias + list(raw["avisos_calidad"]),
    }

    if planta == PLANTA_NO_RECONOCIDA:
        return {**base, "enfermedad": ENFERMEDAD_NO_DETERMINADA, "estado": ESTADO_NO_CONCLUYENTE,
                "gravedad": "No determinada", "determinado": False, "motivo": "planta"}

    if raw["confianza_enfermedad"] < umbral_enfermedad:
        return {**base, "enfermedad": ENFERMEDAD_NO_DETERMINADA, "estado": ESTADO_NO_CONCLUYENTE,
                "gravedad": "No determinada", "determinado": False, "motivo": "enfermedad"}

    enfermedad = raw["enfermedad"]
    if fuente_planta == "modelo_local" and not es_etiqueta_sana(enfermedad) \
            and (planta, enfermedad) not in raw["pares_entrenados"]:
        base["advertencias"].append(
            "El modelo no vio esta enfermedad en esta especie durante su entrenamiento; interprétalo como orientativo."
        )

    if es_etiqueta_sana(enfermedad):
        return {**base, "enfermedad": enfermedad, "estado": ESTADO_SANA, "gravedad": "Ninguna",
                "determinado": True, "motivo": None}
    return {**base, "enfermedad": enfermedad, "estado": ESTADO_ENFERMA,
            "gravedad": gravedad_por_area(raw["area_afectada"]), "determinado": True, "motivo": None}


async def _redactar(resultado: dict) -> dict:
    """Agrega explicación y recomendaciones. Solo usa Flora cuando el CNN logró un diagnóstico."""
    if not resultado["determinado"]:
        if resultado["motivo"] == "planta":
            texto = (
                f"No se pudo reconocer la planta con suficiente confianza "
                f"({resultado['confianza_planta'] * 100:.0f}%, mínimo {settings.UMBRAL_PLANTA * 100:.0f}%). "
                "Para no inventar un resultado, no se emite diagnóstico. Sube una imagen más clara."
            )
        else:
            texto = (
                f"Se reconoció la planta ({resultado['planta']}), pero el modelo no pudo determinar la enfermedad "
                f"con suficiente confianza ({resultado['confianza_enfermedad'] * 100:.0f}%, mínimo "
                f"{settings.UMBRAL_ENFERMEDAD * 100:.0f}%). Prueba con una imagen más clara de la zona afectada."
            )
        return {**resultado, "explicacion": texto, "recomendaciones": list(CONSEJOS_IMAGEN)}

    base = _texto_base(resultado["enfermedad"])
    explicacion, recomendaciones = base["explicacion"], list(base["recomendaciones"])

    if settings.FLORA_EXPLICA_DIAGNOSTICO:
        flora = await ai_service.explicar_diagnostico(resultado)
        if flora:
            explicacion, recomendaciones = flora["explicacion"], flora["recomendaciones"]

    if resultado["estado"] == ESTADO_ENFERMA:
        explicacion += " La gravedad estimada considera el aspecto de la hoja."
    return {**resultado, "explicacion": explicacion, "recomendaciones": recomendaciones}


class DiagnosticoNoDisponible(Exception):
    """Ni el CNN local ni Gemini Vision pudieron analizar la imagen. `str(err)` es apto para el usuario."""

    def __init__(self, detalle_tecnico: str = "") -> None:
        super().__init__("No pudimos analizar la imagen en este momento. Inténtalo nuevamente en unos minutos.")
        self.detalle_tecnico = detalle_tecnico


def _segmentar_bytes(contenido: bytes, diagnostico: dict) -> tuple[dict | None, str | None]:
    """La segmentación nunca interrumpe el diagnóstico."""
    try:
        imagen = leer_imagen_desde_bytes(contenido)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Segmentación no disponible: %s", exc)
        return None, "error_de_inferencia"

    planta = diagnostico.get("planta")
    if not planta or planta == PLANTA_NO_RECONOCIDA:
        motivo = "planta_no_identificada"
    elif diagnostico.get("estado") == ESTADO_NO_CONCLUYENTE:
        motivo = "diagnostico_no_concluyente"
    else:
        try:
            seg, motivo = segmentation_service.evaluar(
                imagen, planta, diagnostico.get("enfermedad"), diagnostico.get("nombre_cientifico"),
            )
            if seg:
                return seg, None
        except Exception as exc:  # noqa: BLE001
            logger.warning("Segmentación U-Net no disponible: %s", exc)
            motivo = "error_de_inferencia"

    try:
        return segmentation_service.resaltar_color(imagen), motivo
    except Exception as exc:  # noqa: BLE001
        logger.warning("Realce por color no disponible: %s", exc)
        return None, motivo


def _adjuntar_segmentacion(resultado: dict, seg: dict | None, motivo: str | None) -> dict:
    """Adjunta el realce disponible y reserva la medición para U-Net."""
    resultado.setdefault("segmentacion", None)
    resultado["area_afectada"] = None
    resultado["motivo_segmentacion"] = motivo
    if not seg:
        return resultado
    resultado["segmentacion"] = seg
    if seg["metodo"] == segmentation_service.METODO_UNET:
        resultado["area_afectada"] = seg["area_afectada"]
    return resultado


async def _diagnosticar_con_cnn(contenido: bytes, content_type: str) -> dict:
    raw = await run_in_threadpool(cnn_service.clasificar, contenido)
    externo = None
    if raw["confianza_planta"] < settings.UMBRAL_PLANTA and fallback_configurado():
        externo = await identificar_planta_externa(contenido, content_type)

    decision = decidir(raw, externo)
    seg, motivo = await run_in_threadpool(_segmentar_bytes, contenido, decision)
    decision["area_afectada"] = seg["area_afectada"] if seg else None
    resultado = await _redactar(decision)
    resultado["fuente_diagnostico"] = FUENTE_CNN
    return _adjuntar_segmentacion(resultado, seg, motivo)


async def _diagnosticar_con_gemini(contenido: bytes) -> dict:
    imagen, mime = await run_in_threadpool(preparar_para_vision, contenido)
    datos = await diagnosticar_con_gemini_vision(imagen, mime)
    seg, motivo = await run_in_threadpool(_segmentar_bytes, contenido, datos)
    return _adjuntar_segmentacion({
        **datos,
        "fuente_diagnostico": FUENTE_GEMINI,
        "fuente_planta": FUENTE_GEMINI,
        "version_modelo": FUENTE_GEMINI,
        "area_afectada": None,
        "advertencias": [
            "Análisis visual con IA: las confianzas son estimaciones orientativas, no probabilidades calibradas."
        ],
    }, seg, motivo)


async def diagnosticar(contenido: bytes, content_type: str = "image/jpeg") -> dict:
    """
    Diagnóstico híbrido: CNN local si hay modelos entrenados; si no (o si fallan al cargar), Gemini Vision.
    Lanza ValueError si la imagen no se puede leer y DiagnosticoNoDisponible si ambas vías fallan.
    """
    await run_in_threadpool(leer_imagen_desde_bytes, contenido)  # ValueError si no es una imagen válida

    detalles: list[str] = []
    if cnn_service.modelos_disponibles():
        try:
            return await _diagnosticar_con_cnn(contenido, content_type)
        except ModeloNoDisponible as err:
            detalles.append(f"CNN: {err.detalle_tecnico}")
            logger.warning("CNN local no utilizable, se usa Gemini Vision: %s", err.detalle_tecnico)

    try:
        return await _diagnosticar_con_gemini(contenido)
    except GeminiVisionNoDisponible as err:
        detalles.append(f"Gemini: {err.detalle_tecnico}")
    raise DiagnosticoNoDisponible(" | ".join(detalles))



def a_salida(d: Diagnostico, advertencias: list[str] | None = None, area_afectada: float | None = None,
             segmentacion: dict | None = None) -> DiagnosticoOut:
    """Convierte un registro de la base de datos al esquema de respuesta (también para registros antiguos)."""
    confianza_enfermedad = d.confianza_enfermedad if d.confianza_enfermedad is not None else (d.confianza or 0) / 100
    if area_afectada is None:
        area_afectada = d.area_afectada
    seg_out = None
    if d.metodo_segmentacion or segmentacion:
        mascara = None
        if segmentacion and settings.SEGMENTACION_DEVOLVER_MASCARA:
            mascara = base64.b64encode(segmentacion["overlay_png"]).decode("ascii")
        seg_out = SegmentacionOut(
            metodo=d.metodo_segmentacion or segmentacion["metodo"],
            area_afectada=area_afectada,
            version_modelo=d.version_segmentacion,
            visual_base64=mascara,
            aproximada=(d.metodo_segmentacion or segmentacion["metodo"]) != segmentation_service.METODO_UNET,
        )
    return DiagnosticoOut(
        id=d.id,
        planta=d.planta.nombre_comun if d.planta else PLANTA_NO_RECONOCIDA,
        nombre_cientifico=d.nombre_cientifico or (d.planta.nombre_cientifico if d.planta else None),
        confianza_planta=d.confianza_planta,
        enfermedad=d.enfermedad,
        confianza_enfermedad=confianza_enfermedad,
        estado=d.estado or calcular_estado(d.enfermedad),
        gravedad=d.gravedad,
        explicacion=d.explicacion or "",
        recomendaciones=[r.texto for r in d.recomendaciones],
        advertencias=advertencias if advertencias is not None else (d.advertencias or []),
        tiene_mascara_binaria=bool(d.archivo_mascara_binaria and settings.SEGMENTACION_DEVOLVER_MASCARA),
        tiene_imagen=bool(d.archivo_imagen),
        tiene_mascara=bool(d.archivo_mascara and settings.SEGMENTACION_DEVOLVER_MASCARA),
        fuente_planta=d.fuente_planta,
        fuente_diagnostico=d.fuente_diagnostico,
        version_modelo=d.version_modelo,
        area_afectada=area_afectada,
        segmentacion=seg_out,
        fecha=d.creado_en,
    )


def guardar_diagnostico(db: Session, usuario_id: int, resultado: dict) -> Diagnostico:
    """Persiste un resultado ya validado por el motor y lo agrega al historial."""
    planta = None
    if resultado["planta"] != PLANTA_NO_RECONOCIDA:
        planta = db.query(Planta).filter(Planta.nombre_comun == resultado["planta"]).first()
        if not planta:
            planta = Planta(
                nombre_comun=resultado["planta"],
                nombre_cientifico=resultado["nombre_cientifico"],
            )
            db.add(planta)
            db.flush()
        elif not planta.nombre_cientifico and resultado["nombre_cientifico"]:
            planta.nombre_cientifico = resultado["nombre_cientifico"]

    diagnostico = Diagnostico(
        usuario_id=usuario_id,
        planta_id=planta.id if planta else None,
        enfermedad=resultado["enfermedad"],
        confianza=round(resultado["confianza_enfermedad"] * 100, 1),
        confianza_planta=resultado["confianza_planta"],
        confianza_enfermedad=resultado["confianza_enfermedad"],
        nombre_cientifico=resultado["nombre_cientifico"],
        fuente_planta=resultado["fuente_planta"],
        fuente_diagnostico=resultado["fuente_diagnostico"],
        version_modelo=resultado["version_modelo"],
        gravedad=resultado["gravedad"],
        estado=resultado["estado"],
        explicacion=resultado["explicacion"],
        advertencias=resultado.get("advertencias", []),
        area_afectada=(resultado.get("segmentacion") or {}).get("area_afectada"),
        metodo_segmentacion=(resultado.get("segmentacion") or {}).get("metodo"),
        version_segmentacion=(resultado.get("segmentacion") or {}).get("version_modelo"),
    )
    db.add(diagnostico)
    db.flush()

    for texto in resultado["recomendaciones"]:
        db.add(Recomendacion(diagnostico_id=diagnostico.id, texto=texto))
    db.add(Historial(usuario_id=usuario_id, diagnostico_id=diagnostico.id))
    db.flush()
    return diagnostico
