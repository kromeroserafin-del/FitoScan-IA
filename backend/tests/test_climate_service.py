import asyncio
from unittest.mock import AsyncMock

import httpx

from app.services import climate_service


def test_pronostico_y_cache_preservan_fuente_y_fecha(monkeypatch):
    monkeypatch.setattr(climate_service, "_cache", {})
    respuesta = httpx.Response(
        200,
        request=httpx.Request("GET", climate_service.OPEN_METEO_URL),
        json={
            "elevation": 1540,
            "current": {"temperature_2m": 14, "wind_speed_10m": 12},
            "daily": {
                "time": ["2026-12-04", "2026-12-05"],
                "temperature_2m_min": [2, -1],
                "uv_index_max": [5.1],
                "shortwave_radiation_sum": [16],
            },
        },
    )
    consultar = AsyncMock(return_value=respuesta)
    monkeypatch.setattr(httpx.AsyncClient, "get", consultar)

    async def ejecutar():
        original = await climate_service.obtener_clima(-12.0, -76.0, "papa", 2)
        cacheado = await climate_service.obtener_clima(-12.0, -76.0, "maíz", 2)
        assert original["fuente"] == "open-meteo"
        assert original["altitud_m"] == 1540
        assert original["actual"]["viento_kmh"] == 12
        assert original["pronostico"][0]["indice_uv_max"] == 5.1
        assert original["pronostico"][0]["radiacion_solar_mj_m2"] == 16
        assert original["pronostico"][1]["indice_uv_max"] is None
        assert any(riesgo["tipo"] == "helada" for riesgo in original["riesgos"])
        assert cacheado["cultivo"] == "maíz"
        assert cacheado["cache"]
        assert cacheado["consultado_en"] == original["consultado_en"]
        consultar.assert_awaited_once()

    asyncio.run(ejecutar())
