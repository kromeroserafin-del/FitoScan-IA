"""Evolución del cultivo: gravedad y área afectada (t0 vs t1 vs t2...)."""
import unittest

from app.services.followup_service import calcular_evolucion, evolucion_inicial, variacion_area


class CalcularEvolucionTests(unittest.TestCase):
    def test_menor_gravedad_indica_mejoria(self):
        self.assertEqual(calcular_evolucion("Media", "Baja"), "Mejorando")

    def test_mayor_gravedad_indica_empeoramiento(self):
        self.assertEqual(calcular_evolucion("Baja", "Alta"), "Empeorando")

    def test_misma_gravedad_no_asume_cambio(self):
        self.assertEqual(calcular_evolucion("Media", "Media"), "Sin cambios significativos")

    def test_planta_sana_es_saludable(self):
        self.assertEqual(calcular_evolucion("Alta", "Ninguna"), "Saludable")
        self.assertEqual(calcular_evolucion("Ninguna", "Baja"), "Empeorando")

    def test_gravedad_no_determinada_es_no_concluyente(self):
        self.assertEqual(calcular_evolucion("No determinada", "Alta"), "No concluyente")
        self.assertEqual(calcular_evolucion("Alta", "No determinada"), "No concluyente")

    def test_area_reducida_es_mejoria(self):
        self.assertEqual(calcular_evolucion("Media", "Media", 30.0, 15.0, "unet", "unet"), "Mejorando")

    def test_area_aumentada_es_empeoramiento(self):
        self.assertEqual(calcular_evolucion("Baja", "Baja", 10.0, 22.0, "unet", "unet"), "Empeorando")

    def test_cambio_de_area_pequeno_no_es_significativo(self):
        self.assertEqual(calcular_evolucion("Baja", "Baja", 10.0, 12.0, "unet", "unet"),
                         "Sin cambios significativos")

    def test_areas_de_metodos_distintos_no_se_comparan(self):
        self.assertEqual(calcular_evolucion("Media", "Media", 30.0, 5.0, "unet", "heuristica_color"),
                         "Sin cambios significativos")
        self.assertIsNone(variacion_area(30.0, 5.0, "unet", "heuristica_color"))

    def test_variacion_area(self):
        self.assertEqual(variacion_area(30.0, 12.5, "unet", "unet"), -17.5)
        self.assertIsNone(variacion_area(30.0, 12.5, "heuristica_color", "heuristica_color"))

    def test_evolucion_inicial(self):
        self.assertEqual(evolucion_inicial("Ninguna"), "Saludable")
        self.assertEqual(evolucion_inicial("Media"), "Sin cambios significativos")
        self.assertEqual(evolucion_inicial("No determinada"), "No concluyente")
