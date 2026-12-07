"""Segmentación, clasificador de intenciones, Flora (chatbot) y control de calidad del dataset. Sin TensorFlow ni red."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user
from app.api.routes import chatbot
from app.db.database import Base, get_db
from app.models.password_reset import CodigoRecuperacion  # noqa: F401
from app.models.user import Usuario
from app.services import intent_service, segmentation_service
from app.services.ai_service import MENSAJE_FUERA_DE_DOMINIO, AIService
from ml import dataset_quality
from ml.segmentation.metrics import metricas_conjunto, metricas_mascara


def _hoja_con_lesion() -> tuple[np.ndarray, np.ndarray]:
    imagen = np.full((100, 100, 3), (40, 140, 50), dtype=np.uint8)  # verde
    real = np.zeros((100, 100), dtype=np.uint8)
    imagen[20:40, 20:50] = (20, 120, 200)  # lesión marrón-naranja (BGR)
    real[20:40, 20:50] = 1
    return imagen, real


class MetricasSegmentacionTests(unittest.TestCase):
    def test_prediccion_perfecta(self):
        _, real = _hoja_con_lesion()
        m = metricas_mascara(real, real)
        self.assertEqual((m["iou"], m["dice"], m["precision"], m["recall"]), (1.0, 1.0, 1.0, 1.0))

    def test_valores_conocidos(self):
        real = np.array([[1, 1, 0, 0]], dtype=np.uint8)
        pred = np.array([[1, 0, 1, 0]], dtype=np.uint8)  # tp=1 fp=1 fn=1
        m = metricas_mascara(real, pred)
        self.assertAlmostEqual(m["iou"], 1 / 3, places=4)
        self.assertAlmostEqual(m["dice"], 0.5, places=4)
        self.assertAlmostEqual(m["precision"], 0.5, places=4)
        self.assertAlmostEqual(m["recall"], 0.5, places=4)

    def test_conjunto_agrega_pares(self):
        _, real = _hoja_con_lesion()
        resultado = metricas_conjunto([real, real], [real, np.zeros_like(real)])
        self.assertIn("iou", str(resultado))


class SegmentacionServicioTests(unittest.TestCase):
    def test_realce_por_color_marca_mancha_rodeada_de_verde_sin_area(self):
        foto = np.zeros((180, 180, 3), dtype=np.uint8)
        cv2.ellipse(foto, (90, 90), (62, 55), 0, 0, 360, (35, 150, 45), -1)
        cv2.circle(foto, (90, 90), 5, (30, 100, 180), -1)
        seg = segmentation_service.resaltar_color(foto)
        self.assertIsNotNone(seg)
        self.assertIsNone(seg["area_afectada"])
        self.assertNotIn("mascara_png", seg)
        overlay = cv2.imdecode(np.frombuffer(seg["overlay_png"], np.uint8), cv2.IMREAD_COLOR)
        self.assertGreater(int(overlay[90, 90, 2]), int(foto[90, 90, 2]))
        self.assertIsNone(segmentation_service.resaltar_color(np.full_like(foto, (30, 100, 180))))

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.patch = patch.object(segmentation_service, "directorio_modelos", lambda: Path(self.dir.name))
        self.patch.start()
        segmentation_service.reiniciar_cache()

    def tearDown(self):
        self.patch.stop()
        segmentation_service.reiniciar_cache()
        self.dir.cleanup()

    def test_sin_pesos_no_devuelve_area_ni_mascara(self):
        imagen, _ = _hoja_con_lesion()
        estado = segmentation_service.estado()
        self.assertFalse(estado["modelo_disponible"])
        self.assertTrue(estado["pendiente_de_entrenamiento"])
        self.assertIsNone(estado["metodo_activo"])
        self.assertIsNone(segmentation_service.segmentar(imagen, "Tomate"))

    def test_segmentacion_excluye_fondo_y_dibuja_lesion_en_rojo(self):
        imagen = np.zeros((4, 4, 3), dtype=np.uint8)
        clases = np.array([[2, 1, 0, 0], [1, 1, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        modelo = type("SalidaControlada", (), {"predict": lambda self, *a, **k: np.eye(3)[clases][None]})()
        with patch.dict(segmentation_service._cache, intentado=True, modelo=modelo, meta={
            "image_size": 4, "version": "fixture", "plantas_validadas": ["Tomate"],
        }):
            resultado = segmentation_service.segmentar(imagen, "Tomate")
            self.assertEqual(resultado["area_afectada"], 25.0)
            self.assertIsNone(segmentation_service.segmentar(imagen, None))
            self.assertIsNone(segmentation_service.segmentar(imagen, "Pimiento"))
        mascara = cv2.imdecode(np.frombuffer(resultado["mascara_png"], np.uint8), cv2.IMREAD_GRAYSCALE)
        overlay = cv2.imdecode(np.frombuffer(resultado["overlay_png"], np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(int((mascara > 0).sum()), 1)
        self.assertEqual(tuple(overlay[0, 0]), (0, 0, 255))
        self.assertEqual(tuple(overlay[0, 1]), (0, 0, 0))

    def test_umbral_y_dominio_conservan_solamente_lesion_admitida(self):
        clases = np.array([[[0.1, 0.4, 0.5], [0.2, 0.2, 0.6]]])
        np.testing.assert_array_equal(segmentation_service.clases_semanticas(clases, 0.55), [[1, 2]])
        with patch.dict(segmentation_service._cache, intentado=True, modelo=object(), meta={
            "plantas_validadas": ["Manzano"], "diagnosticos_validados": {"manzano": ["roya del manzano"]},
        }):
            self.assertIsNone(segmentation_service.segmentar(np.zeros((4, 4, 3), np.uint8), "Manzano", "Oídio"))

    def test_sin_tejido_no_hay_denominador(self):
        tejido = np.zeros((4, 4), dtype=bool)
        self.assertIsNone(segmentation_service.porcentaje_afectado(tejido, tejido))
        tejido[1, 1] = True
        self.assertEqual(segmentation_service.porcentaje_afectado(np.zeros_like(tejido), tejido), 0.0)

    def test_dominio_reconoce_nombre_cientifico_y_excluye_diagnosticos_mixtos(self):
        imagen = np.zeros((4, 4, 3), dtype=np.uint8)
        modelo = type("SalidaControlada", (), {"predict": lambda self, *a, **k: np.ones((1, 4, 4, 3))})()
        probabilidades = np.zeros((1, 4, 4, 3), dtype=np.float32)
        probabilidades[..., 1] = 1
        with patch.dict(segmentation_service._cache, intentado=True, modelo=modelo, meta={
            "image_size": 4, "version": "fixture", "plantas_validadas": ["Malus domestica", "Manzano"],
            "diagnosticos_validados": {"malus domestica": ["Roya del cedro"], "manzano": ["Roya del cedro"]},
        }), patch.object(modelo, "predict", return_value=probabilidades) as predict:
            self.assertIsNotNone(segmentation_service.segmentar(imagen, "Árbol de manzana", "Roya del cedro.", "Malus domestica"))
            self.assertIsNotNone(segmentation_service.segmentar(imagen, "Manzano (Malus domestica)", "Roya del cedro", "Malus domestica Borkh."))
            self.assertIsNone(segmentation_service.segmentar(imagen, "Manzano", "Roya del cedro", "Glycine max"))
            self.assertIsNone(segmentation_service.segmentar(imagen, "Soja (Malus domestica)", "Roya del cedro"))
            self.assertIsNone(segmentation_service.segmentar(imagen, "Árbol de manzana", "Roya del cedro u oídio", "Malus domestica"))
            self.assertEqual(predict.call_count, 2)

    def test_metadatos_invalidos_no_activan_unet(self):
        (Path(self.dir.name) / segmentation_service.ARCHIVO_MODELO).write_bytes(b"x")
        segmentation_service.reiniciar_cache()
        self.assertFalse(segmentation_service.estado()["modelo_disponible"])


class ClasificadorIntencionesTests(unittest.TestCase):
    def setUp(self):
        intent_service.reiniciar_cache()

    def tearDown(self):
        intent_service.reiniciar_cache()

    def test_modelo_entrenado_responde_con_intencion_valida_y_confianza(self):
        if not intent_service.disponible():
            self.skipTest("clasificador de intenciones no entrenado")
        r = intent_service.clasificar("cada cuanto debo regar mi lechuga")
        self.assertEqual(r["intencion"], "RIEGO")
        self.assertTrue(0.0 <= r["confianza"] <= 1.0)

    def test_intenciones_conocidas(self):
        if not intent_service.disponible():
            self.skipTest("clasificador de intenciones no entrenado")
        from ml.intents import INTENCIONES
        for texto in ("tiene pulgones y mosca blanca", "cuando podo el rosal", "que abono uso para tomate"):
            self.assertIn(intent_service.clasificar(texto)["intencion"], INTENCIONES)

    def test_modelo_no_disponible_devuelve_none(self):
        with tempfile.TemporaryDirectory() as vacio, \
                patch.object(intent_service, "directorio_modelos", lambda: Path(vacio)):
            intent_service.reiniciar_cache()
            self.assertFalse(intent_service.disponible())
            self.assertIsNone(intent_service.clasificar("riego"))
            self.assertTrue(intent_service.estado()["pendiente_de_entrenamiento"])

    def test_texto_vacio(self):
        self.assertIsNone(intent_service.clasificar("   "))


class FloraTests(unittest.TestCase):
    def setUp(self):
        self.ia = AIService()

    def _responder(self, intencion, es_agricola=True, conversacion="c-test"):
        with patch.object(AIService, "_llamar_api_externa", new=AsyncMock(return_value="respuesta Gemini")) as api, \
                patch.object(AIService, "_es_tema_agricola", new=AsyncMock(return_value=es_agricola)) as filtro:
            texto = asyncio.run(self.ia.responder("hola", conversacion, None, intencion))
        return texto, api, filtro

    def test_fuera_de_dominio_con_alta_confianza_se_rechaza_sin_gemini(self):
        texto, api, filtro = self._responder({"intencion": "FUERA_DE_DOMINIO", "confianza": 0.95})
        self.assertEqual(texto, MENSAJE_FUERA_DE_DOMINIO)
        api.assert_not_called()
        filtro.assert_not_called()

    def test_intencion_agricola_confiable_omite_filtro_y_pasa_pista_a_gemini(self):
        texto, api, filtro = self._responder({"intencion": "RIEGO", "confianza": 0.9})
        self.assertEqual(texto, "respuesta Gemini")
        filtro.assert_not_called()
        mensajes = api.call_args.args[0]
        self.assertTrue(any("RIEGO" in m["content"] for m in mensajes if m["role"] == "system"))

    def test_baja_confianza_usa_el_filtro_de_gemini(self):
        texto, api, filtro = self._responder({"intencion": "RIEGO", "confianza": 0.2}, conversacion="c-baja")
        filtro.assert_called_once()
        self.assertEqual(texto, "respuesta Gemini")

    def test_sin_clasificador_mantiene_flujo_anterior(self):
        texto, _, filtro = self._responder(None, es_agricola=False, conversacion="c-none")
        filtro.assert_called_once()
        self.assertEqual(texto, MENSAJE_FUERA_DE_DOMINIO)


class ChatbotApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sf = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.sf() as db:
            db.add(Usuario(id=1, nombre="T", correo="t@example.invalid", password_hash="x"))
            db.commit()
        app = FastAPI()
        app.include_router(chatbot.router, prefix="/api")

        def override_db():
            with self.sf() as db:
                yield db

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_mensaje_registra_intencion_y_origen(self):
        with patch.object(chatbot.intent_service, "clasificar",
                          return_value={"intencion": "PLAGAS", "confianza": 0.88}), \
                patch.object(chatbot.ai_service, "responder", new=AsyncMock(return_value="Usa trampas")):
            resp = self.client.post("/api/chatbot/mensaje", json={"mensaje": "tengo pulgones"})
        self.assertEqual(resp.status_code, 200, resp.text)
        datos = resp.json()
        self.assertEqual((datos["intencion"], datos["origen"]), ("PLAGAS", "gemini"))

    def test_fuera_de_dominio_se_resuelve_localmente(self):
        with patch.object(chatbot.intent_service, "clasificar",
                          return_value={"intencion": "FUERA_DE_DOMINIO", "confianza": 0.97}), \
                patch.object(chatbot.ai_service, "responder", new=AsyncMock(return_value=MENSAJE_FUERA_DE_DOMINIO)):
            datos = self.client.post("/api/chatbot/mensaje", json={"mensaje": "quien gano el mundial"}).json()
        self.assertEqual(datos["origen"], "local")

    def test_estado_informa_clasificador(self):
        datos = self.client.get("/api/chatbot/estado").json()
        self.assertIn("clasificador_intenciones", datos)


class CalidadDatasetTests(unittest.TestCase):
    def _escribir(self, ruta: Path, imagen: np.ndarray):
        ok, buf = cv2.imencode(ruta.suffix, imagen)
        assert ok
        ruta.write_bytes(buf.tobytes())

    def test_segmentacion_detecta_problemas(self):
        with tempfile.TemporaryDirectory() as tmp:
            imgs, masks = Path(tmp, "images"), Path(tmp, "masks")
            imgs.mkdir()
            masks.mkdir()
            rng = np.random.default_rng(0)
            base = rng.integers(0, 255, (32, 32, 3), dtype=np.uint8)
            mascara = np.zeros((32, 32), dtype=np.uint8)
            mascara[5:10, 5:10] = 255
            self._escribir(imgs / "ok.png", base)
            self._escribir(masks / "ok.png", mascara)
            self._escribir(imgs / "dup.png", base)  # duplicado exacto de ok.png
            self._escribir(masks / "dup.png", mascara)
            self._escribir(imgs / "sinmask.png", rng.integers(0, 255, (32, 32, 3), dtype=np.uint8))
            (imgs / "rota.png").write_bytes(b"no imagen")
            (masks / "rota.png").write_bytes(b"no imagen")
            (imgs / "nota.txt").write_text("x")
            self._escribir(masks / "huerfana.png", mascara)
            informe = dataset_quality.revisar_segmentacion(imgs, masks)
            self.assertIn("sinmask.png", informe["mascaras_faltantes"])
            self.assertIn("huerfana.png", informe["mascaras_huerfanas"])
            self.assertTrue(informe["corruptas"])
            self.assertIn("nota.txt", informe["formatos_invalidos"])
            self.assertTrue(informe["duplicados"])
            self.assertTrue(informe["problemas"])

    def test_directorios_vacios_no_son_aptos(self):
        with tempfile.TemporaryDirectory() as tmp:
            informe = dataset_quality.revisar_segmentacion(Path(tmp, "a"), Path(tmp, "b"))
            self.assertEqual(informe["pares_validos"], 0)
            self.assertTrue(informe["problemas"])

    def test_clasificacion_detecta_etiquetas_faltantes_y_desbalance(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            filas = ["imagen,planta,nombre_cientifico,enfermedad,estado"]
            for i in range(8):
                self._escribir(carpeta / f"a{i}.png", np.full((16, 16, 3), i * 20, dtype=np.uint8))
                filas.append(f"a{i}.png,Cafe,Coffea,Roya,Enfermedad")
            self._escribir(carpeta / "b0.png", np.full((16, 16, 3), 250, dtype=np.uint8))
            filas.append("b0.png,Salvia,Salvia,,Enfermedad")  # enfermedad faltante
            filas.append("fantasma.png,Cafe,Coffea,Roya,Enfermedad")  # imagen inexistente
            csv_path = carpeta / "metadata.csv"
            csv_path.write_text("\n".join(filas), encoding="utf-8")
            informe = dataset_quality.revisar_clasificacion(csv_path, carpeta)
            self.assertTrue(informe["problemas"])
            self.assertIn("fantasma.png", str(informe["imagenes_faltantes"]))
            self.assertTrue(informe["clases_insuficientes"])


if __name__ == "__main__":
    unittest.main()
