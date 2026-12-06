"""Pruebas del flujo independiente de seguimiento y sus registros sucesivos."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user
from app.api.routes import diagnostico, historial, panel, seguimiento
from app.db.database import Base, get_db
from app.models.password_reset import CodigoRecuperacion  # noqa: F401
from app.models.user import Usuario


class SeguimientoApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.session_factory() as db:
            db.add_all([
                Usuario(id=1, nombre="Test", correo="test@example.invalid", password_hash="x"),
                Usuario(id=2, nombre="Otro", correo="otro@example.invalid", password_hash="x"),
            ])
            db.commit()

        self.directorio_temporal = TemporaryDirectory()
        self.usuario_actual = {"id": 1}
        self.app = FastAPI()
        self.app.include_router(seguimiento.router, prefix="/api")
        self.app.include_router(diagnostico.router, prefix="/api")
        self.app.include_router(historial.router, prefix="/api")
        self.app.include_router(panel.router, prefix="/api")

        def override_db():
            with self.session_factory() as db:
                yield db

        self.app.dependency_overrides[get_db] = override_db
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=self.usuario_actual["id"])
        self.mock_analyzer = patch.object(seguimiento, "diagnosticar", self._diagnosticar)
        self.mock_directory = patch.object(
            seguimiento,
            "DIRECTORIO_IMAGENES",
            Path(self.directorio_temporal.name),
        )
        self.mock_analyzer.start()
        self.mock_directory.start()

    def tearDown(self):
        self.mock_analyzer.stop()
        self.mock_directory.stop()
        self.directorio_temporal.cleanup()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    @staticmethod
    async def _diagnosticar(content, content_type):
        assert content in (b"initial-photo", b"followup-photo", b"followup-photo-2")
        assert content_type == "image/jpeg"
        severity = "Alta" if content == b"initial-photo" else "Baja"
        return {
            "planta": "Café",
            "nombre_cientifico": "Coffea arabica",
            "confianza_planta": 0.98,
            "enfermedad": "Roya del café",
            "confianza_enfermedad": 0.95,
            "fuente_planta": "modelo_local",
            "fuente_diagnostico": "cnn",
            "version_modelo": "test",
            "gravedad": severity,
            "estado": "Enfermedad detectada",
            "explicacion": "Prueba",
            "recomendaciones": ["Seguir observando la planta"],
        }

    def test_flujo_independiente_multimagen_historial_y_aislamiento(self):
        with TestClient(self.app) as client:
            creado = client.post("/api/seguimiento/iniciar", data={"observaciones": "Inicio"}, files={
                "imagen": ("initial.jpg", b"initial-photo", "image/jpeg"),
            })
            self.assertEqual(creado.status_code, 201, creado.text)
            inicial = creado.json()
            self.assertEqual(inicial["diagnostico_inicial"], "Roya del café")
            self.assertEqual(inicial["gravedad_inicial"], "Alta")
            self.assertEqual(len(inicial["registros"]), 1)
            ficha = f"/api/seguimiento/{inicial['id_seguimiento']}"
            self.assertEqual(client.patch(ficha, json={"latitud": -12.0464}).status_code, 422)
            ubicacion = {"latitud": -12.0464, "longitud": -77.0428, "nombre_ficha": "Café de prueba"}
            self.assertEqual(client.patch(ficha, json=ubicacion).status_code, 200)
            persistido = client.get(ficha).json()
            self.assertEqual({campo: persistido[campo] for campo in ubicacion}, ubicacion)
            self.assertEqual(
                client.get(f"/api/seguimiento/{inicial['id_seguimiento']}/imagen/inicial").content,
                b"initial-photo",
            )

            tratamiento = client.post(
                f"/api/seguimiento/{inicial['id_seguimiento']}/tratamiento",
                json={
                    "tratamiento": "Aplicación de fungicida",
                    "producto": "Producto A",
                    "dosis": "5 ml/L",
                    "fecha": date.today().isoformat(),
                    "costo": 12.5,
                    "observaciones": "Aplicado al amanecer",
                },
            )
            self.assertEqual(tratamiento.status_code, 201, tratamiento.text)

            primera_comparacion = client.post(
                f"/api/seguimiento/{inicial['id_seguimiento']}/registro",
                data={"observaciones": "Mejora visible"},
                files={"imagen": ("followup.jpg", b"followup-photo", "image/jpeg")},
            )
            self.assertEqual(primera_comparacion.status_code, 201, primera_comparacion.text)
            data = primera_comparacion.json()
            self.assertEqual(data["evolucion"], "No concluyente")
            self.assertEqual(data["gravedad_inicial"], "Alta")
            self.assertEqual(data["gravedad_actual"], "Baja")
            self.assertEqual(len(data["registros"]), 2)
            self.assertEqual(data["tratamientos"][0]["producto"], "Producto A")
            self.assertEqual(
                client.get(f"/api/seguimiento/{data['id_seguimiento']}/imagen/{data['registros'][-1]['id_registro']}").content,
                b"followup-photo",
            )

            segunda_comparacion = client.post(
                f"/api/seguimiento/{inicial['id_seguimiento']}/registro",
                files={"imagen": ("followup2.jpg", b"followup-photo-2", "image/jpeg")},
            )
            self.assertEqual(segunda_comparacion.status_code, 201, segunda_comparacion.text)
            self.assertEqual(len(segunda_comparacion.json()["registros"]), 3)
            self.assertEqual(segunda_comparacion.json()["evolucion"], "No concluyente")

            actividad = client.get("/api/historial/actividad?tipo=todo")
            self.assertEqual(actividad.status_code, 200, actividad.text)
            self.assertTrue(all(item["tipo"] == "diagnostico" for item in actividad.json()))
            self.assertEqual(len(client.get("/api/historial/actividad?tipo=seguimientos").json()), 3)
            self.assertEqual(len(client.get("/api/historial/actividad?tipo=tratamientos").json()), 1)
            estadisticas = client.get("/api/panel/estadisticas")
            self.assertEqual(estadisticas.status_code, 200, estadisticas.text)
            self.assertEqual(estadisticas.json()["seguimientos_realizados"], 1)
            self.assertEqual(estadisticas.json()["cultivos_en_mejora"], 0)
            self.assertEqual(estadisticas.json()["plantas_en_observacion"], 1)
            self.assertEqual(client.get("/api/seguimiento").status_code, 200)

            self.usuario_actual["id"] = 2
            self.assertEqual(client.patch(ficha, json=ubicacion).status_code, 404)
            self.assertEqual(client.get("/api/seguimiento/").json(), [])
            self.assertEqual(client.get(f"/api/seguimiento/{inicial['id_seguimiento']}").status_code, 404)
            self.assertEqual(
                client.get(f"/api/seguimiento/{inicial['id_seguimiento']}/imagen/inicial").status_code,
                404,
            )
            self.app.dependency_overrides.pop(get_current_user)
            self.assertEqual(client.get("/api/seguimiento/").status_code, 401)

    def test_iniciar_desde_diagnostico_reutiliza_registro_y_valida_imagen(self):
        async def analizar(contenido, content_type):
            resultado = await self._diagnosticar(contenido, content_type)
            return {**resultado, "advertencias": [], "area_afectada": None}

        foto = {"imagen": ("hoja.jpg", b"initial-photo", "image/jpeg")}
        with patch.object(diagnostico, "diagnosticar", analizar), TestClient(self.app) as client:
            analisis = client.post("/api/diagnostico/analizar", files=foto)
            self.assertEqual(analisis.status_code, 200, analisis.text)
            datos = {"referencia_diagnostico": analisis.json()["referencia_seguimiento"]}
            with patch.object(seguimiento, "diagnosticar", side_effect=AssertionError("No debe ejecutar otro diagnóstico")):
                alterada = {"imagen": ("hoja.jpg", b"followup-photo", "image/jpeg")}
                self.assertEqual(client.post("/api/seguimiento/iniciar", files=alterada, data=datos).status_code, 400)
                self.usuario_actual["id"] = 2
                self.assertEqual(client.post("/api/seguimiento/iniciar", files=foto, data=datos).status_code, 400)
                self.usuario_actual["id"] = 1
                creado = client.post("/api/seguimiento/iniciar", files=foto, data=datos)
                self.assertEqual(creado.status_code, 201, creado.text)
                self.assertEqual(creado.json()["diagnostico_inicial"], analisis.json()["enfermedad"])
                stats = client.get("/api/panel/estadisticas").json()
                self.assertEqual(stats["diagnosticos_realizados"], 1)
                original = analisis.json()["id"]
                crop_id = creado.json()["id_seguimiento"]
                self.assertEqual(client.get(f"/api/diagnostico/{original}").json()["seguimiento_id"], crop_id)
                self.assertEqual(client.get(f"/api/diagnostico/{original}/imagen").content, b"initial-photo")
                repetido = client.post("/api/seguimiento/iniciar", data={"diagnostico_id": original})
                self.assertEqual(repetido.json()["id_seguimiento"], crop_id)
                ruta = f"/api/seguimiento/{crop_id}"
                self.assertEqual(client.delete(ruta).status_code, 200)
                self.assertEqual(client.get(ruta).status_code, 404)
                self.assertEqual(client.get("/api/seguimiento/").json(), [])
                self.assertEqual(client.get("/api/seguimiento/?archivados=true").json()[0]["id_seguimiento"], crop_id)
                self.assertEqual(client.get(f"/api/diagnostico/{original}/imagen").content, b"initial-photo")
                self.usuario_actual["id"] = 2
                self.assertEqual(client.post(ruta + "/restaurar").status_code, 404)
                self.usuario_actual["id"] = 1
                self.assertEqual(client.post(ruta + "/restaurar").json()["id_seguimiento"], crop_id)

    def test_seguimiento_con_segmentacion_compara_areas_t0_t1_t2(self):
        areas = {b"t0": 40.0, b"t1": 20.0, b"t2": 21.0, b"t3": 8.0}

        async def diagnosticar(content, content_type):
            base = await self._diagnosticar(b"followup-photo", content_type)
            base["gravedad"] = "Media"
            base["segmentacion"] = {
                "metodo": "unet", "version_modelo": "modelo-prueba", "area_afectada": areas[content],
                "overlay_png": b"\x89PNG-" + content, "mascara_png": b"\x89PNG-binaria-" + content,
            }
            return base

        with patch.object(seguimiento, "diagnosticar", diagnosticar), TestClient(self.app) as client:
            creado = client.post("/api/seguimiento/iniciar", files={"imagen": ("a.jpg", b"t0", "image/jpeg")})
            self.assertEqual(creado.status_code, 201, creado.text)
            inicial = creado.json()
            self.assertEqual(inicial["area_inicial"], 40.0)
            self.assertEqual(inicial["registros"][0]["evolucion"], "Sin cambios significativos")
            sid = inicial["id_seguimiento"]
            self.assertEqual(client.get(f"/api/seguimiento/{sid}/mascara/inicial").content, b"\x89PNG-t0")

            t1 = client.post(f"/api/seguimiento/{sid}/registro", files={"imagen": ("b.jpg", b"t1", "image/jpeg")}, data={"foto_equivalente": True})
            self.assertEqual(t1.json()["evolucion"], "Mejorando")
            self.assertEqual(t1.json()["registros"][-1]["variacion_area"], -20.0)

            t2 = client.post(f"/api/seguimiento/{sid}/registro", files={"imagen": ("c.jpg", b"t2", "image/jpeg")}, data={"foto_equivalente": True})
            datos = t2.json()
            self.assertEqual(datos["evolucion"], "Sin cambios significativos")  # t1 -> t2
            self.assertEqual(datos["evolucion_total"], "Mejorando")  # t0 -> t2
            self.assertEqual(datos["variacion_area_total"], -19.0)
            did = inicial["id_diagnostico_inicial"]
            recuperado = client.get(f"/api/diagnostico/{did}").json()
            self.assertTrue(recuperado["tiene_mascara_binaria"])
            self.assertEqual(recuperado["segmentacion"]["version_modelo"], "modelo-prueba")
            self.assertEqual(client.get(f"/api/diagnostico/{did}/mascara-binaria").content, b"\x89PNG-binaria-t0")
            t3 = client.post(f"/api/seguimiento/{sid}/registro", files={"imagen": ("d.jpg", b"t3", "image/jpeg")})
            self.assertEqual(t3.json()["evolucion"], "No concluyente")
            self.assertIsNone(t3.json()["variacion_area_total"])
            self.assertEqual(client.get(f"/api/seguimiento/{sid}/mascara/999").status_code, 404)


if __name__ == "__main__":
    unittest.main()
