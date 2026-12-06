"""Pruebas de reintentos limitados de la API compatible con Gemini."""
import asyncio
from unittest.mock import patch

import httpx

from app.services.ai_service import AIService


class RespuestaMock:
    def __init__(self, status_code, data=None, text=""):
        self.status_code = status_code
        self._data = data or {}
        self.text = text

    def json(self):
        return self._data


class ClienteMock:
    respuestas = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def post(self, *args, **kwargs):
        return self.respuestas.pop(0)


def test_reintenta_429_un_solo_retry(monkeypatch):
    respuestas = [
        RespuestaMock(429, text="quota exceeded"),
        RespuestaMock(200, {"choices": [{"message": {"content": "Respuesta recuperada"}}]}),
    ]
    ClienteMock.respuestas = respuestas

    async def sin_espera(_):
        return None

    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: ClienteMock())
    monkeypatch.setattr(asyncio, "sleep", sin_espera)

    async def ejecutar():
        return await AIService()._llamar_api_externa([{"role": "user", "content": "Hola"}])

    assert asyncio.run(ejecutar()) == "Respuesta recuperada"
    assert ClienteMock.respuestas == []


def test_no_reintenta_401(monkeypatch):
    from app.services.ai_service import AIServiceUnavailable

    ClienteMock.respuestas = [RespuestaMock(401, text="invalid api key")]
    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: ClienteMock())

    async def ejecutar():
        return await AIService()._llamar_api_externa([{"role": "user", "content": "Hola"}])

    try:
        asyncio.run(ejecutar())
    except AIServiceUnavailable as err:
        assert "clave" in err.mensaje_usuario.lower()
    else:
        raise AssertionError("Se esperaba AIServiceUnavailable")
