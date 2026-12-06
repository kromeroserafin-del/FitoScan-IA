"""Verifica que reabrir y continuar usa la información persistida."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.routes import chatbot, clima
from app.db.database import SessionLocal
from app.main import app
from app.models.diagnosis import Diagnostico


def _cuenta(client):
    password = "Clave-Pruebas-Fito1!"
    r = client.post("/api/auth/registro", json={
        "nombre": "Pruebas FitoScan", "correo": f"{uuid4().hex}@example.com",
        "password": password, "confirmar_password": password,
    })
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_reabrir_flora_y_clima_reutiliza_la_base_sin_llamadas_externas():
    with TestClient(app) as client:
        propietario, visitante = _cuenta(client), _cuenta(client)
        usuario_id = client.get("/api/usuarios/me", headers=propietario).json()["id"]
        with SessionLocal.begin() as db:
            diagnostico = Diagnostico(
                usuario_id=usuario_id, enfermedad="Manchas de prueba", gravedad="Media",
                confianza=81.5, estado="Enfermedad detectada", explicacion="Lesiones observadas.",
            )
            db.add(diagnostico)
            db.flush()
            diagnostico_id = diagnostico.id
        proveedor = AsyncMock(return_value="Revisa las hojas del tomate.")
        with patch.object(chatbot.ai_service, "responder", proveedor):
            primero = client.post("/api/chatbot/mensaje", headers=propietario, json={
                "mensaje": "Tomate con manchas", "diagnostico_id": diagnostico_id,
            })
            assert primero.status_code == 200, primero.text
            cid = primero.json()["conversation_id"]
            recuperado = client.get(f"/api/chatbot/conversaciones/{cid}", headers=propietario)
            assert [t["mensaje"] for t in recuperado.json()["mensajes"]] == ["Tomate con manchas"]
            assert recuperado.json()["contexto"]["explicacion"] == "Lesiones observadas."
            proveedor.assert_awaited_once()
            assert client.get(f"/api/chatbot/conversaciones/{cid}", headers=visitante).status_code == 404
            assert client.post("/api/chatbot/mensaje", headers=visitante, json={
                "mensaje": "Continúa", "conversation_id": cid,
            }).status_code == 404
            segundo = client.post("/api/chatbot/mensaje", headers=propietario, json={
                "mensaje": "¿Y después?", "conversation_id": cid,
            })
            assert segundo.json()["conversation_id"] == cid
            assert proveedor.await_args.args[2]["id"] == diagnostico_id
            assert proveedor.await_args.args[2]["enfermedad"] == "Manchas de prueba"
            assert proveedor.await_args.kwargs["historial_persistido"] == [
                {"role": "user", "content": "Tomate con manchas"},
                {"role": "assistant", "content": "Revisa las hojas del tomate."},
            ]
            nuevo = client.post("/api/chatbot/mensaje", headers=propietario, json={"mensaje": "Pimiento"})
            assert nuevo.json()["conversation_id"] != cid
            assert proveedor.await_args.kwargs["historial_persistido"] == []
            actividad = client.get("/api/historial/actividad?tipo=flora", headers=propietario).json()
            assert len(actividad) == 2
            assert {a["referencia"] for a in actividad} == {cid, nuevo.json()["conversation_id"]}

        consulta = AsyncMock(return_value={
            "latitud": -12.04, "longitud": -77.04, "cultivo": "Tomate", "actual": {"temperatura_c": 20},
            "consultado_en": datetime.now(timezone.utc), "recomendacion": "Cuida el riego.",
            "pronostico": [{"fecha": "2026-12-06", "temperatura_max_c": 25, "temperatura_min_c": 18}],
        })
        with patch.object(clima, "obtener_clima", consulta):
            creada = client.post("/api/clima/consultas", headers=propietario, json={
                "latitud": -12.04, "longitud": -77.04, "cultivo": "Tomate", "ubicacion": "Lima",
            })
            assert creada.status_code == 201, creada.text
            original = creada.json()
            path = f"/api/clima/consultas/{original['id']}"
            assert client.get(path, headers=propietario).json() == original
            assert client.get(path, headers=visitante).status_code == 404
            consulta.assert_awaited_once()
            assert original["evaluacion"]["titulo"] == "Condiciones favorables"
            actividad = client.get("/api/historial/actividad", headers=propietario).json()
            assert {a["tipo"] for a in actividad} == {"diagnostico", "consulta", "clima"}
            actualizada = client.post("/api/clima/consultas", headers=propietario, json={
                "latitud": -12.04, "longitud": -77.04, "cultivo": "Tomate", "ubicacion": "Lima",
                "consulta_origen_id": original["id"],
            })
            assert actualizada.status_code == 201, actualizada.text
            assert actualizada.json()["id"] != original["id"]
            assert consulta.await_args.kwargs["forzar"] is True
            assert client.get(path, headers=propietario).json() == original
