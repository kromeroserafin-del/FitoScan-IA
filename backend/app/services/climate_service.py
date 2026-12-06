"""Inteligencia climática usando Open-Meteo (gratuito, sin API key).

Incluye caché en memoria con TTL para evitar consultas repetidas.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL_MINUTOS = 20
_MAX_CACHE = 128

# WMO weather interpretation codes (subset)
_WMO = {
    0: "Cielo despejado",
    1: "Mayormente despejado",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Niebla",
    48: "Niebla con escarcha",
    51: "Llovizna ligera",
    53: "Llovizna moderada",
    55: "Llovizna intensa",
    61: "Lluvia ligera",
    63: "Lluvia moderada",
    65: "Lluvia intensa",
    71: "Nieve ligera",
    73: "Nieve moderada",
    75: "Nieve intensa",
    80: "Chubascos ligeros",
    81: "Chubascos moderados",
    82: "Chubascos fuertes",
    95: "Tormenta",
}


@dataclass
class _CacheEntry:
    expires_at: datetime
    payload: dict[str, Any]


_cache: dict[str, _CacheEntry] = {}


def _cache_key(lat: float, lon: float, dias: int) -> str:
    return f"{lat:.4f},{lon:.4f},{dias}"


def _limpiar_cache() -> None:
    now = datetime.now(timezone.utc)
    expirados = [k for k, v in _cache.items() if v.expires_at <= now]
    for k in expirados:
        _cache.pop(k, None)
    while len(_cache) > _MAX_CACHE:
        _cache.pop(next(iter(_cache)))


def _descripcion_tiempo(codigo: int | None) -> str | None:
    if codigo is None:
        return None
    return _WMO.get(int(codigo), f"Código meteorológico {codigo}")


def _riesgos(actual: dict[str, Any], pronostico: list[dict[str, Any]], cultivo: str | None) -> list[dict[str, str]]:
    riesgos: list[dict[str, str]] = []
    temp = actual.get("temperatura_c")
    humedad = actual.get("humedad_relativa_pct")
    precip = actual.get("precipitacion_mm") or 0
    prob_lluvia = max((d.get("probabilidad_precipitacion_pct") or 0 for d in pronostico), default=0)
    lluvia_total = sum((d.get("precipitacion_mm") or 0 for d in pronostico), 0)
    nombre_cultivo = cultivo or "el cultivo"

    if temp is not None and temp >= 32:
        riesgos.append({"nivel": "alto", "tipo": "calor", "mensaje": f"Temperatura alta ({temp:.1f}°C). Revisa la humedad del suelo de {nombre_cultivo}, riega según necesidad y considera sombreado temporal en las horas de mayor calor."})
    elif temp is not None and temp <= 5:
        riesgos.append({"nivel": "alto", "tipo": "frio", "mensaje": f"Temperatura baja ({temp:.1f}°C). Riesgo de daño por frío en {nombre_cultivo}."})

    dias_helada = [d["fecha"] for d in pronostico
                   if d.get("temperatura_min_c") is not None and d["temperatura_min_c"] <= 0]
    if dias_helada:
        riesgos.append({"nivel": "alto", "tipo": "helada",
                        "mensaje": f"Mínima prevista de 0 °C o menos el {dias_helada[0]}. Protege los cultivos sensibles."})

    if humedad is not None and humedad >= 85 and temp is not None and temp >= 18:
        riesgos.append({"nivel": "medio", "tipo": "hongos", "mensaje": "La humedad alta con temperatura templada favorece algunos hongos foliares. Inspecciona el follaje, facilita la ventilación y evita mojar las hojas al regar."})
    if precip >= 10 or lluvia_total >= 20 or prob_lluvia >= 70:
        riesgos.append({"nivel": "medio", "tipo": "lluvia", "mensaje": "Lluvias previstas o recientes: revisa drenaje y evita aplicaciones foliares antes de lluvia."})
    if humedad is not None and humedad <= 35 and (temp is not None and temp >= 28):
        riesgos.append({"nivel": "medio", "tipo": "sequia", "mensaje": "Ambiente seco y cálido: monitorea riego y marchitez."})
    if not riesgos:
        if temp is None or humedad is None:
            riesgos.append({"nivel": "bajo", "tipo": "datos_insuficientes", "mensaje": "Faltan datos de temperatura o humedad para evaluar los riesgos climáticos."})
        else:
            riesgos.append({"nivel": "bajo", "tipo": "general", "mensaje": "No se detectan riesgos climáticos severos con los datos actuales."})
    return riesgos


def _recomendacion(riesgos: list[dict[str, str]]) -> str:
    if any(r["tipo"] == "datos_insuficientes" for r in riesgos):
        return "Comprueba las condiciones en la parcela antes de ajustar el riego o la protección del cultivo."
    niveles = {r["nivel"] for r in riesgos}
    if "alto" in niveles:
        return "Prioriza monitoreo del cultivo hoy: ajusta riego/protección y revisa síntomas relacionados con el riesgo detectado."
    if "medio" in niveles:
        return "Realiza monitoreo preventivo y adapta labores agrícolas al pronóstico de las próximas 72 horas."
    return "Condiciones estables. Mantén el plan de manejo habitual y continúa el seguimiento del cultivo."


async def obtener_clima(
    latitud: float, longitud: float, cultivo: str | None = None, dias_pronostico: int = 3, *, forzar: bool = False,
) -> dict[str, Any]:
    _limpiar_cache()
    key = _cache_key(latitud, longitud, dias_pronostico)
    now = datetime.now(timezone.utc)
    cached = _cache.get(key)
    if not forzar and cached and cached.expires_at > now:
        payload = dict(cached.payload)
        payload["cache"] = True
        payload["cultivo"] = cultivo
        payload["riesgos"] = _riesgos(payload["actual"], payload["pronostico"], cultivo)
        payload["recomendacion"] = _recomendacion(payload["riesgos"])
        return payload

    params = {
        "latitude": latitud,
        "longitude": longitud,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        "daily": (
            "temperature_2m_max,temperature_2m_min,precipitation_sum,"
            "precipitation_probability_max,uv_index_max,shortwave_radiation_sum,weather_code"
        ),
        "forecast_days": dias_pronostico,
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(OPEN_METEO_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    current = data.get("current", {})
    daily = data.get("daily", {})
    actual = {
        "temperatura_c": current.get("temperature_2m"),
        "sensacion_termica_c": current.get("apparent_temperature"),
        "humedad_relativa_pct": current.get("relative_humidity_2m"),
        "precipitacion_mm": current.get("precipitation"),
        "viento_kmh": current.get("wind_speed_10m"),
        "codigo_tiempo": current.get("weather_code"),
        "tiempo_descripcion": _descripcion_tiempo(current.get("weather_code")),
        "observado_en": current.get("time"),
    }
    fechas = daily.get("time", []) or []
    def valor_diario(variable: str, indice: int) -> float | None:
        valores = daily.get(variable) or []
        return valores[indice] if indice < len(valores) else None

    pronostico = []
    for i, fecha in enumerate(fechas):
        pronostico.append({
            "fecha": fecha,
            "codigo_tiempo": valor_diario("weather_code", i),
            "temperatura_max_c": valor_diario("temperature_2m_max", i),
            "temperatura_min_c": valor_diario("temperature_2m_min", i),
            "precipitacion_mm": valor_diario("precipitation_sum", i),
            "probabilidad_precipitacion_pct": valor_diario("precipitation_probability_max", i),
            "indice_uv_max": valor_diario("uv_index_max", i),
            "radiacion_solar_mj_m2": valor_diario("shortwave_radiation_sum", i),
        })

    riesgos = _riesgos(actual, pronostico, cultivo)
    payload = {
        "fuente": "open-meteo",
        "consultado_en": now,
        "cache": False,
        "latitud": latitud,
        "longitud": longitud,
        "cultivo": cultivo,
        "altitud_m": data.get("elevation"),
        "actual": actual,
        "pronostico": pronostico,
        "riesgos": riesgos,
        "recomendacion": _recomendacion(riesgos),
    }
    _cache[key] = _CacheEntry(expires_at=now + timedelta(minutes=CACHE_TTL_MINUTOS), payload=dict(payload))
    return payload
