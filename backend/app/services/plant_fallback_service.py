"""
Fallback visual EXTERNO y OPCIONAL para identificar la especie cuando el modelo local no tiene
confianza suficiente. Se activa solo con PLANT_FALLBACK_ENABLED=true y una clave en backend/.env.

Proveedores soportados: Pl@ntNet (`plantnet`) y Plant.id (`plantid`). La clave nunca sale del backend.
Solo identifica la ESPECIE; la enfermedad sigue siendo decidida por el modelo local.
"""
import base64
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger("fitoscan.fallback")

URLS_OFICIALES = {
    "plantnet": "https://my-api.plantnet.org/v2/identify/all",
    "plantid": "https://plant.id/api/v3/identification",
}


def fallback_configurado() -> bool:
    return bool(
        settings.PLANT_FALLBACK_ENABLED
        and settings.PLANT_FALLBACK_API_KEY.strip()
        and settings.PLANT_FALLBACK_PROVIDER.strip().lower() in URLS_OFICIALES
    )


def _url() -> str:
    return settings.PLANT_FALLBACK_URL.strip() or URLS_OFICIALES[settings.PLANT_FALLBACK_PROVIDER.strip().lower()]


async def _plantnet(client: httpx.AsyncClient, imagen: bytes, content_type: str) -> dict | None:
    respuesta = await client.post(
        _url(),
        params={"api-key": settings.PLANT_FALLBACK_API_KEY.strip(), "lang": "es", "nb-results": 3},
        files={"images": ("planta.jpg", imagen, content_type)},
        data={"organs": "auto"},
    )
    respuesta.raise_for_status()
    resultados = respuesta.json().get("results") or []
    if not resultados:
        return None
    mejor = resultados[0]
    especie = mejor.get("species", {})
    cientifico = especie.get("scientificNameWithoutAuthor") or especie.get("scientificName")
    comunes = especie.get("commonNames") or []
    return {"planta": comunes[0] if comunes else cientifico, "nombre_cientifico": cientifico,
            "confianza": float(mejor.get("score", 0.0))}


async def _plantid(client: httpx.AsyncClient, imagen: bytes, content_type: str) -> dict | None:
    b64 = base64.b64encode(imagen).decode()
    respuesta = await client.post(
        _url(),
        params={"language": "es", "details": "common_names"},
        headers={"Api-Key": settings.PLANT_FALLBACK_API_KEY.strip()},
        json={"images": [f"data:{content_type};base64,{b64}"]},
    )
    respuesta.raise_for_status()
    resultado = respuesta.json().get("result", {})
    sugerencias = (resultado.get("classification") or {}).get("suggestions") or []
    if not sugerencias:
        return None
    mejor = sugerencias[0]
    comunes = (mejor.get("details") or {}).get("common_names") or []
    return {"planta": comunes[0] if comunes else mejor.get("name"), "nombre_cientifico": mejor.get("name"),
            "confianza": float(mejor.get("probability", 0.0))}


async def identificar_planta_externa(imagen: bytes, content_type: str = "image/jpeg") -> dict | None:
    """
    Devuelve {"planta", "nombre_cientifico", "confianza", "proveedor"} o None si el servicio no está
    configurado, falla o no alcanza PLANT_FALLBACK_MIN_CONFIDENCE.
    """
    if not fallback_configurado():
        return None
    proveedor = settings.PLANT_FALLBACK_PROVIDER.strip().lower()
    try:
        async with httpx.AsyncClient(timeout=settings.PLANT_FALLBACK_TIMEOUT_SECONDS) as client:
            if proveedor == "plantnet":
                resultado = await _plantnet(client, imagen, content_type)
            else:
                resultado = await _plantid(client, imagen, content_type)
    except Exception as err:  # noqa: BLE001 - el mensaje de httpx puede incluir la URL con la clave
        logger.warning("Fallback visual (%s) no disponible: %s", proveedor, type(err).__name__)
        return None

    if not resultado or not resultado.get("planta"):
        return None
    if resultado["confianza"] < settings.PLANT_FALLBACK_MIN_CONFIDENCE:
        return None
    return {**resultado, "proveedor": proveedor}
