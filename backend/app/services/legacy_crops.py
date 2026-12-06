"""Integra seguimientos anteriores en el expediente asociado al diagnóstico original."""
import json

from sqlalchemy.orm import Session

from app.models.diagnosis import Diagnostico, calcular_estado
from app.models.seguimiento import RegistroSeguimiento, SeguimientoCultivo, SeguimientoCultivoLegacy, Tratamiento


def integrar_cultivos_anteriores(db: Session) -> None:
    anteriores = db.query(SeguimientoCultivoLegacy).order_by(
        SeguimientoCultivoLegacy.fecha, SeguimientoCultivoLegacy.id_seguimiento,
    )
    for anterior in anteriores:
        inicial = db.query(Diagnostico).filter_by(id=anterior.id_diagnostico, usuario_id=anterior.id_usuario).first()
        actual = db.query(Diagnostico).filter_by(id=anterior.diagnostico_actual_id, usuario_id=anterior.id_usuario).first()
        if inicial is None or actual is None:
            continue

        cultivo = db.query(SeguimientoCultivo).filter_by(
            id_usuario=anterior.id_usuario, id_diagnostico_inicial=inicial.id,
        ).order_by(SeguimientoCultivo.id_seguimiento).first()
        if cultivo is None:
            cultivo = SeguimientoCultivo(
                id_usuario=anterior.id_usuario, id_diagnostico_inicial=inicial.id,
                planta=inicial.planta.nombre_comun if inicial.planta else "Planta no reconocida",
                fecha_inicio=inicial.creado_en, imagen_inicial="",
                archivo_imagen_inicial=inicial.archivo_imagen or "",
                archivo_mascara_inicial=inicial.archivo_mascara,
                estado_inicial=inicial.estado or calcular_estado(inicial.enfermedad),
                diagnostico_inicial=inicial.enfermedad, gravedad_inicial=inicial.gravedad,
                confianza_inicial=_confianza(inicial), explicacion_inicial=inicial.explicacion or "",
                recomendaciones_iniciales=_recomendaciones(inicial),
                area_inicial=inicial.area_afectada, metodo_area_inicial=inicial.metodo_segmentacion,
            )
            db.add(cultivo)
            db.flush()
            cultivo.imagen_inicial = f"/api/seguimiento/{cultivo.id_seguimiento}/imagen/inicial"
            if inicial.id != actual.id:
                db.add(RegistroSeguimiento(
                    id_seguimiento=cultivo.id_seguimiento, diagnostico_id=inicial.id, fecha=inicial.creado_en,
                    imagen=cultivo.imagen_inicial, archivo_imagen=inicial.archivo_imagen or "",
                    archivo_mascara=inicial.archivo_mascara, estado_actual=cultivo.estado_inicial,
                    diagnostico_actual=inicial.enfermedad, gravedad_actual=inicial.gravedad,
                    confianza_actual=_confianza(inicial), evolucion="Registro inicial",
                    explicacion=inicial.explicacion or "", recomendaciones=_recomendaciones(inicial),
                    area_afectada=inicial.area_afectada, metodo_area=inicial.metodo_segmentacion,
                ))

        existente = db.query(RegistroSeguimiento).filter_by(
            id_seguimiento=cultivo.id_seguimiento, diagnostico_id=actual.id,
        ).first()
        if existente is None:
            existente = RegistroSeguimiento(
                id_seguimiento=cultivo.id_seguimiento, diagnostico_id=actual.id, fecha=anterior.fecha,
                imagen=anterior.imagen_url, archivo_imagen=anterior.archivo_imagen or actual.archivo_imagen or "",
                archivo_mascara=actual.archivo_mascara, estado_actual=anterior.estado_cultivo,
                diagnostico_actual=anterior.enfermedad_actual, gravedad_actual=anterior.gravedad_actual,
                confianza_actual=anterior.confianza_actual, evolucion=anterior.evolucion,
                observaciones=anterior.observaciones, explicacion=actual.explicacion or "",
                recomendaciones=_recomendaciones(actual), area_afectada=actual.area_afectada,
                metodo_area=actual.metodo_segmentacion,
            )
            db.add(existente)
            db.flush()
        db.query(Tratamiento).filter(
            Tratamiento.id_usuario == anterior.id_usuario,
            Tratamiento.id_diagnostico.in_((inicial.id, actual.id)),
            Tratamiento.id_seguimiento.is_(None),
        ).update({Tratamiento.id_seguimiento: cultivo.id_seguimiento})


def _confianza(d: Diagnostico) -> float:
    return d.confianza_enfermedad if d.confianza_enfermedad is not None else d.confianza / 100


def _recomendaciones(d: Diagnostico) -> str:
    return json.dumps([r.texto for r in d.recomendaciones], ensure_ascii=False)
