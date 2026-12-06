"""Pruebas de la política de confianza (umbrales), sin TensorFlow ni red."""
from app.services.diagnosis_service import (
    ENFERMEDAD_NO_DETERMINADA,
    ESTADO_ENFERMA,
    ESTADO_NO_CONCLUYENTE,
    ESTADO_SANA,
    PLANTA_NO_RECONOCIDA,
    decidir,
)


def _raw(cp=0.94, ce=0.91, planta="Salvia", enfermedad="Oídio", area=20.0):
    return {
        "planta": planta, "nombre_cientifico": "Salvia officinalis", "confianza_planta": cp,
        "enfermedad": enfermedad, "confianza_enfermedad": ce, "area_afectada": area,
        "avisos_calidad": [], "version_modelo": "t", "pares_entrenados": {("Salvia", "Oídio")},
    }


def test_confianza_alta_devuelve_diagnostico_completo():
    r = decidir(_raw())
    assert (r["planta"], r["enfermedad"]) == ("Salvia", "Oídio")
    assert r["estado"] == ESTADO_ENFERMA and r["gravedad"] == "Media" and r["determinado"]
    assert r["confianza_planta"] == 0.94 and r["confianza_enfermedad"] == 0.91


def test_planta_con_baja_confianza_no_se_inventa():
    r = decidir(_raw(cp=0.55, ce=0.99))
    assert r["planta"] == PLANTA_NO_RECONOCIDA
    assert r["enfermedad"] == ENFERMEDAD_NO_DETERMINADA  # sin planta fiable no se afirma enfermedad
    assert r["estado"] == ESTADO_NO_CONCLUYENTE and r["confianza_planta"] == 0.55


def test_enfermedad_con_baja_confianza_es_no_determinada():
    r = decidir(_raw(ce=0.40))
    assert r["planta"] == "Salvia"
    assert r["enfermedad"] == ENFERMEDAD_NO_DETERMINADA and r["gravedad"] == "No determinada"


def test_umbral_es_inclusivo_en_070():
    assert decidir(_raw(cp=0.70, ce=0.70))["determinado"]
    assert not decidir(_raw(cp=0.699, ce=0.99))["determinado"]


def test_fallback_externo_solo_identifica_especie():
    externo = {"planta": "Romero", "nombre_cientifico": "Salvia rosmarinus", "confianza": 0.8, "proveedor": "plantnet"}
    r = decidir(_raw(cp=0.3, ce=0.95, planta="Salvia"), externo)
    assert r["planta"] == "Romero" and r["fuente_planta"] == "externo:plantnet"
    assert r["confianza_planta"] == 0.8
    assert any("externo" in a for a in r["advertencias"])


def test_planta_sana():
    r = decidir(_raw(enfermedad="Sana"))
    assert r["estado"] == ESTADO_SANA and r["gravedad"] == "Ninguna"


def test_gravedad_por_area_afectada():
    assert decidir(_raw(area=5))["gravedad"] == "Baja"
    assert decidir(_raw(area=15))["gravedad"] == "Media"
    assert decidir(_raw(area=60))["gravedad"] == "Alta"
