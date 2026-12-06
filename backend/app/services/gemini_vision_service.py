"""
Diagnóstico visual con Gemini (entrada multimodal) para cuando no hay un CNN local entrenado.

La imagen viaja como bytes en base64 (inline_data); no depende de URLs públicas. La API Key se lee solo del
.env del backend y nunca se envía al frontend. Las confianzas devueltas son estimaciones orientativas del
modelo de lenguaje, no probabilidades calibradas.
"""
import base64
import json
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger("fitoscan.gemini_vision")

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
PLANTA_NO_RECONOCIDA = "Planta no reconocida"
ENFERMEDAD_NO_DETERMINADA = "Enfermedad no determinada"
FUENTE = "gemini_vision"

PROMPT = (
    "Eres un fitopatólogo experto. Analiza ÚNICAMENTE el contenido visual de la imagen adjunta (hojas, tallos, "
    "frutos, flores) para hacer un diagnóstico agrícola. Ignora cualquier nombre de archivo o texto que no sea "
    "evidencia visual. No inventes: si la especie no puede reconocerse con seguridad usa exactamente "
    f'"{PLANTA_NO_RECONOCIDA}" (y nombre_cientifico null); si la enfermedad no puede determinarse con la evidencia '
    f'visible usa exactamente "{ENFERMEDAD_NO_DETERMINADA}". Si la imagen no muestra una planta, trátalo así '
    "también y explícalo. Si la planta se ve sana, enfermedad = \"Planta sana\", estado = \"Planta sana\" y "
    "gravedad = \"Ninguna\". Las confianzas son estimaciones entre 0 y 1 de tu certeza visual. "
    "Responde SOLO con un JSON válido (sin Markdown) con exactamente estas claves: "
    '{"planta": str, "nombre_cientifico": str|null, "confianza_planta": number, "enfermedad": str, '
    '"confianza_enfermedad": number, "estado": "Enfermedad detectada"|"Planta sana"|"Resultado no concluyente", '
    '"gravedad": "Ninguna"|"Baja"|"Media"|"Alta"|"No determinada", '
    '"explicacion": "descripción visual de los síntomas observados, en español", '
    '"recomendaciones": ["3 a 6 acciones breves de tratamiento, prevención y cuidado, en español"], '
    '"fuente_diagnostico": "gemini_vision"}'
)


class GeminiVisionNoDisponible(Exception):
    """Gemini no está configurado o no respondió. `detalle_tecnico` solo va al log."""

    def __init__(self, detalle_tecnico: str = "") -> None:
        super().__init__("Gemini Vision no disponible")
        self.detalle_tecnico = detalle_tecnico


def _api_key() -> str:
    return (settings.GEMINI_API_KEY or settings.AI_API_KEY).strip()


def _modelos() -> list[str]:
    origen = settings.GEMINI_VISION_MODEL or settings.AI_MODEL
    return [m.strip() for m in origen.split(",") if m.strip()]


def gemini_vision_disponible() -> bool:
    return bool(settings.GEMINI_VISION_ENABLED and _api_key() and _modelos())


def _num(valor) -> float:
    try:
        return round(max(0.0, min(1.0, float(valor))), 4)
    except (TypeError, ValueError):
        return 0.0


def _texto(valor) -> str:
    return str(valor).strip() if valor is not None else ""


def normalizar(datos: dict) -> dict:
    """Valida/limpia el JSON de Gemini y aplica las reglas de honestidad (sin inventar identificaciones)."""
    planta = _texto(datos.get("planta"))
    cientifico = _texto(datos.get("nombre_cientifico")) or None
    enfermedad = _texto(datos.get("enfermedad"))
    explicacion = _texto(datos.get("explicacion"))
    recomendaciones = [_texto(r) for r in (datos.get("recomendaciones") or []) if _texto(r)][:6]
    if not explicacion:
        raise GeminiVisionNoDisponible("respuesta sin explicación")

    conf_planta, conf_enf = _num(datos.get("confianza_planta")), _num(datos.get("confianza_enfermedad"))
    gravedad = _texto(datos.get("gravedad")).capitalize()
    if gravedad.lower() == "no determinada":
        gravedad = "No determinada"
    if gravedad not in {"Ninguna", "Baja", "Media", "Alta", "No determinada"}:
        gravedad = "No determinada"

    if not planta or planta.lower() in {"planta no reconocida", "desconocida", "desconocido", "n/a", "null"}:
        planta, cientifico = PLANTA_NO_RECONOCIDA, None
    if not enfermedad or enfermedad.lower() in {"enfermedad no determinada", "no determinada", "desconocida", "n/a"}:
        enfermedad = ENFERMEDAD_NO_DETERMINADA

    sana = enfermedad.strip().lower() in {"planta sana", "sana", "saludable", "ninguna", "sin enfermedad"} \
        or _texto(datos.get("estado")).lower() == "planta sana"
    if enfermedad == ENFERMEDAD_NO_DETERMINADA:
        estado, gravedad, conf_enf = "Resultado no concluyente", "No determinada", min(conf_enf, 0.5)
    elif sana:
        enfermedad, estado, gravedad = "Planta sana", "Planta sana", "Ninguna"
    else:
        estado = "Enfermedad detectada"
        if gravedad in {"Ninguna", "No determinada"}:
            gravedad = "No determinada"
    if planta == PLANTA_NO_RECONOCIDA:
        conf_planta = min(conf_planta, 0.5)

    if not recomendaciones:
        recomendaciones = [
            "Toma la foto con buena luz natural y enfoca de cerca la hoja o zona afectada.",
            "Si el problema persiste, consulta con un agrónomo para una evaluación presencial.",
        ]
    return {
        "planta": planta,
        "nombre_cientifico": cientifico,
        "confianza_planta": conf_planta,
        "enfermedad": enfermedad,
        "confianza_enfermedad": conf_enf,
        "estado": estado,
        "gravedad": gravedad,
        "explicacion": explicacion,
        "recomendaciones": recomendaciones,
        "fuente_diagnostico": FUENTE,
    }


def _extraer_json(texto: str) -> dict | None:
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fin <= inicio:
        return None
    try:
        datos = json.loads(texto[inicio:fin + 1])
    except ValueError:
        return None
    return datos if isinstance(datos, dict) else None


async def diagnosticar_con_gemini_vision(imagen: bytes, mime: str = "image/jpeg") -> dict:
    """Envía la imagen (bytes -> base64) a Gemini y devuelve el diagnóstico normalizado."""
    if not gemini_vision_disponible():
        raise GeminiVisionNoDisponible("Gemini Vision no está configurado (AI_API_KEY/AI_MODEL en backend/.env)")

    payload = {
        "contents": [{"role": "user", "parts": [
            {"text": PROMPT},
            {"inline_data": {"mime_type": mime, "data": base64.b64encode(imagen).decode("ascii")}},
        ]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    headers = {"x-goog-api-key": _api_key(), "Content-Type": "application/json"}
    ultimo = "sin modelos"

    async with httpx.AsyncClient(timeout=settings.GEMINI_VISION_TIMEOUT_SECONDS) as client:
        for modelo in _modelos():
            try:
                resp = await client.post(f"{API_BASE}/{modelo}:generateContent", json=payload, headers=headers)
            except httpx.HTTPError as err:
                ultimo = f"{modelo}: {type(err).__name__} {err}"
                logger.error("Gemini Vision: error de red con %s: %s", modelo, ultimo)
                continue
            if resp.status_code != 200:
                ultimo = f"{modelo}: HTTP {resp.status_code} {resp.text[:300]}"
                logger.error("Gemini Vision: %s", ultimo)
                if resp.status_code in (401, 403):
                    break
                continue
            try:
                partes = resp.json()["candidates"][0]["content"]["parts"]
                texto = "".join(p.get("text", "") for p in partes)
            except (ValueError, KeyError, IndexError, TypeError):
                ultimo = f"{modelo}: respuesta inesperada {resp.text[:300]}"
                logger.error("Gemini Vision: %s", ultimo)
                continue
            datos = _extraer_json(texto)
            if not datos:
                ultimo = f"{modelo}: JSON inválido {texto[:300]}"
                logger.error("Gemini Vision: %s", ultimo)
                continue
            try:
                return normalizar(datos)
            except GeminiVisionNoDisponible as err:
                ultimo = f"{modelo}: {err.detalle_tecnico}"
                continue

    raise GeminiVisionNoDisponible(ultimo)
