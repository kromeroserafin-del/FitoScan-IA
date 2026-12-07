"""Autenticación (JWT), diagnóstico por imagen (archivo inválido, modelos no disponibles) e historial."""
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import auth, chatbot, diagnostico, historial
from app.models.user import Usuario
from app.models.diagnosis import TrabajoDiagnostico
from app.db.database import Base, get_db
from app.models.password_reset import CodigoRecuperacion  # noqa: F401
from app.services import diagnosis_service
from app.services.gemini_vision_service import GeminiVisionNoDisponible


def _png_valido() -> bytes:
    imagen = np.full((64, 64, 3), (30, 120, 40), dtype=np.uint8)
    cv2.circle(imagen, (32, 32), 10, (20, 40, 150), -1)
    ok, buffer = cv2.imencode(".png", imagen)
    assert ok
    return buffer.tobytes()


class ApiBase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.app = FastAPI()
        for router in (auth.router, diagnostico.router, historial.router, chatbot.router):
            self.app.include_router(router, prefix="/api")

        def override_db():
            with self.session_factory() as db:
                yield db

        self.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(self.app)

    def tearDown(self):
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def registrar(self, correo="ana@example.com") -> dict:
        resp = self.client.post("/api/auth/registro", json={
            "nombre": "Ana", "correo": correo, "password": "Clave1234!", "confirmar_password": "Clave1234!"})
        self.assertEqual(resp.status_code, 201, resp.text)
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}


class AutenticacionTests(ApiBase):
    def test_registro_login_y_token(self):
        cabeceras = self.registrar()
        login = self.client.post("/api/auth/login", json={"username": "ana@example.com", "password": "Clave1234!"})
        self.assertEqual(login.status_code, 200, login.text)
        self.assertTrue(login.json()["access_token"])
        self.assertEqual(self.client.get("/api/diagnostico/estado", headers=cabeceras).status_code, 200)

    def test_credenciales_invalidas(self):
        self.registrar()
        mala = self.client.post("/api/auth/login", json={"username": "ana@example.com", "password": "otra"})
        self.assertEqual(mala.status_code, 401)

    def test_sin_token_no_hay_acceso(self):
        self.assertEqual(self.client.get("/api/diagnostico/estado").status_code, 401)
        self.assertEqual(self.client.get("/api/historial/actividad").status_code, 401)

    def test_contrasena_no_se_guarda_en_claro(self):
        from app.models.user import Usuario
        self.registrar()
        with self.session_factory() as db:
            usuario = db.query(Usuario).filter(Usuario.correo == "ana@example.com").one()
            self.assertNotIn("Clave1234!", usuario.password_hash)


class DiagnosticoApiTests(ApiBase):
    def test_trabajo_reutiliza_resultado_y_pertenece_a_su_usuario(self):
        propietaria = self.registrar()
        otra_persona = self.registrar("otra@example.com")
        ruta = f"/api/diagnostico/trabajos/{uuid4()}"
        foto = {"imagen": ("hoja.png", _png_valido(), "image/png")}
        resultado = {
            "planta": "Manzano", "nombre_cientifico": None, "confianza_planta": 0.99,
            "enfermedad": "Planta sana", "confianza_enfermedad": 0.98, "fuente_planta": "gemini_vision",
            "fuente_diagnostico": "gemini_vision", "version_modelo": "prueba", "gravedad": "Ninguna",
            "estado": "Planta sana", "explicacion": "Hoja de prueba", "recomendaciones": [],
        }
        analizar = AsyncMock(return_value=resultado)
        with patch.object(diagnostico, "SessionLocal", self.session_factory), \
                patch.object(diagnostico, "diagnosticar", analizar), \
                patch.object(diagnostico.seguimiento, "_guardar_archivo", return_value=("hoja.png", None)):
            primero = self.client.put(ruta, files=foto, headers=propietaria)
            self.assertEqual(primero.status_code, 202, primero.text)
            self.assertEqual(primero.json()["estado"], "procesando")
            final = self.client.get(ruta, headers=propietaria).json()
            self.assertEqual(final["estado"], "completado")
            repetir = self.client.put(ruta, files=foto, headers=propietaria)
            self.assertEqual(repetir.json()["diagnostico_id"], final["diagnostico_id"])
            self.assertEqual(self.client.get(ruta, headers=otra_persona).status_code, 404)
            self.assertEqual(self.client.put(ruta, files=foto, headers=otra_persona).status_code, 404)
            analizar.assert_awaited_once()
        historial_usuario = self.client.get("/api/historial/", headers=propietaria).json()
        self.assertEqual(len(historial_usuario), 1)

    def test_trabajo_sin_vigencia_informa_interrupcion(self):
        cabeceras = self.registrar()
        solicitud = str(uuid4())
        with self.session_factory.begin() as db:
            usuario = db.query(Usuario).filter_by(correo="ana@example.com").one()
            db.add(TrabajoDiagnostico(id=solicitud, usuario_id=usuario.id, estado="procesando", vence_en=0))
        estado = self.client.get(f"/api/diagnostico/trabajos/{solicitud}", headers=cabeceras)
        self.assertEqual(estado.json()["estado"], "interrumpido")
        self.assertEqual(self.client.get("/api/historial/", headers=cabeceras).json(), [])

    def test_flora_usa_diagnostico_elegido_y_rechaza_diagnostico_ajeno(self):
        propietaria = self.registrar()
        otra_persona = self.registrar("otra@example.com")
        from app.models.diagnosis import Diagnostico

        with self.session_factory() as db:
            usuario = db.query(Usuario).filter_by(correo="ana@example.com").one()
            anterior = Diagnostico(usuario_id=usuario.id, enfermedad="Oídio", gravedad="Baja", confianza=80)
            reciente = Diagnostico(usuario_id=usuario.id, enfermedad="Roya", gravedad="Alta", confianza=90)
            db.add_all([anterior, reciente])
            db.commit()
            diagnostico_id = anterior.id

        with patch.object(chatbot.ai_service, "responder", new_callable=AsyncMock, return_value="Consulta recibida") as responder:
            datos = {"mensaje": "¿Cómo prevengo esta enfermedad?", "diagnostico_id": diagnostico_id}
            respuesta = self.client.post("/api/chatbot/mensaje", headers=propietaria, json=datos)
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(responder.await_args.args[2]["enfermedad"], "Oídio")

            respuesta = self.client.post("/api/chatbot/mensaje", headers=otra_persona, json=datos)
            self.assertEqual(respuesta.status_code, 404)
            self.assertEqual(responder.await_count, 1)

    def test_archivo_con_formato_no_soportado(self):
        cabeceras = self.registrar()
        resp = self.client.post("/api/diagnostico/analizar", headers=cabeceras,
                                files={"imagen": ("nota.txt", b"hola", "text/plain")})
        self.assertEqual(resp.status_code, 400)

    def test_archivo_corrupto_con_tipo_imagen(self):
        cabeceras = self.registrar()
        resp = self.client.post("/api/diagnostico/analizar", headers=cabeceras,
                                files={"imagen": ("rota.png", b"no soy una imagen", "image/png")})
        self.assertEqual(resp.status_code, 400)

    def test_modelos_no_disponibles_devuelve_503(self):
        cabeceras = self.registrar()

        async def gemini_caido(_):
            raise GeminiVisionNoDisponible("sin red")

        with patch.object(diagnosis_service.cnn_service, "modelos_disponibles", return_value=False), \
                patch.object(diagnosis_service, "_diagnosticar_con_gemini", gemini_caido):
            resp = self.client.post("/api/diagnostico/analizar", headers=cabeceras,
                                    files={"imagen": ("hoja.png", _png_valido(), "image/png")})
        self.assertEqual(resp.status_code, 503, resp.text)

    def test_diagnostico_con_segmentacion_y_baja_confianza_se_guarda_en_historial(self):
        cabeceras = self.registrar()
        png = _png_valido()
        resultado = {
            "planta": "Planta no reconocida", "nombre_cientifico": None, "confianza_planta": 0.40,
            "enfermedad": "Enfermedad no determinada", "confianza_enfermedad": 0.30, "fuente_planta": "ninguna",
            "fuente_diagnostico": "cnn", "version_modelo": "t", "gravedad": "No determinada",
            "estado": "Resultado no concluyente", "determinado": False, "motivo": "confianza baja",
            "explicacion": "No concluyente", "recomendaciones": ["Toma otra foto"], "advertencias": ["Baja confianza"],
            "area_afectada": None,
            "segmentacion": {"metodo": "heuristica_color", "version_modelo": None, "area_afectada": 12.5,
                             "mascara_png": png, "overlay_png": png},
        }

        async def falso(*_args, **_kwargs):
            return resultado

        with patch.object(diagnostico, "diagnosticar", falso):
            resp = self.client.post("/api/diagnostico/analizar", headers=cabeceras,
                                    files={"imagen": ("hoja.png", png, "image/png")})
        self.assertEqual(resp.status_code, 200, resp.text)
        datos = resp.json()
        self.assertEqual(datos["estado"], "Resultado no concluyente")
        self.assertTrue(datos["advertencias"])
        self.assertTrue(datos["segmentacion"]["aproximada"])
        self.assertEqual(datos["segmentacion"]["metodo"], "heuristica_color")

        actividad = self.client.get("/api/historial/actividad?tipo=todo", headers=cabeceras)
        self.assertEqual(actividad.status_code, 200, actividad.text)
        self.assertEqual(len(actividad.json()), 1)
        self.assertEqual(len(self.client.get("/api/historial/", headers=cabeceras).json()), 1)

    def test_estado_informa_segmentacion_pendiente(self):
        cabeceras = self.registrar()
        with patch.object(diagnostico.segmentation_service, "estado", return_value={
                "modelo_disponible": False, "metodo_activo": "heuristica_color", "pendiente_de_entrenamiento": True}):
            datos = self.client.get("/api/diagnostico/estado", headers=cabeceras).json()
        self.assertTrue(datos["segmentacion"]["pendiente_de_entrenamiento"])


if __name__ == "__main__":
    unittest.main()
