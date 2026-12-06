"""Generación de alertas automáticas basadas en reglas simples.

No usa daemon en segundo plano; se generan bajo demanda al consultar/actualizar.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.alert import Alerta
from app.models.diagnosis import Diagnostico
from app.models.seguimiento import RegistroSeguimiento, SeguimientoCultivo


def _existe_alerta_activa(db: Session, usuario_id: int, tipo: str, referencia_tipo: str | None, referencia_id: int | None, titulo: str) -> bool:
    q = db.query(Alerta.id_alerta).filter(
        Alerta.usuario_id == usuario_id,
        Alerta.tipo == tipo,
        Alerta.titulo == titulo,
        Alerta.activa.is_(True),
    )
    if referencia_tipo is None:
        q = q.filter(Alerta.referencia_tipo.is_(None))
    else:
        q = q.filter(Alerta.referencia_tipo == referencia_tipo)
    if referencia_id is None:
        q = q.filter(Alerta.referencia_id.is_(None))
    else:
        q = q.filter(Alerta.referencia_id == referencia_id)
    return q.first() is not None


def _crear_alerta(db: Session, *, usuario_id: int, tipo: str, severidad: str, titulo: str, mensaje: str, origen: str, referencia_tipo: str | None = None, referencia_id: int | None = None) -> None:
    if _existe_alerta_activa(db, usuario_id, tipo, referencia_tipo, referencia_id, titulo):
        return
    db.add(Alerta(
        usuario_id=usuario_id,
        tipo=tipo,
        severidad=severidad,
        titulo=titulo[:180],
        mensaje=mensaje,
        origen=origen,
        referencia_tipo=referencia_tipo,
        referencia_id=referencia_id,
    ))


def generar_alertas_usuario(db: Session, usuario_id: int) -> int:
    """Genera alertas por reglas deterministas. Retorna cantidad creada."""
    antes = db.query(Alerta).filter(Alerta.usuario_id == usuario_id).count()

    # Diagnósticos críticos recientes
    recientes = db.query(Diagnostico).filter(Diagnostico.usuario_id == usuario_id).order_by(Diagnostico.fecha.desc()).limit(20).all()
    for d in recientes:
        gravedad = (d.gravedad or "").lower()
        enfermedad = (d.enfermedad or "").lower()
        if "no determinada" in enfermedad:
            continue
        if gravedad == "alta" or "saludable" not in enfermedad and gravedad in {"alta", "media"}:
            sev = "alta" if gravedad == "alta" else "media"
            _crear_alerta(
                db, usuario_id=usuario_id, tipo="diagnostico", severidad=sev,
                titulo=f"Diagnóstico {gravedad or 'relevante'}: {d.enfermedad}",
                mensaje=f"Se detectó {d.enfermedad} en {d.planta or 'cultivo'} con gravedad {d.gravedad or 'no especificada'}. Revisa recomendaciones y programa seguimiento.",
                origen="diagnostico", referencia_tipo="diagnostico", referencia_id=d.id,
            )

    # Seguimientos sin mejora / empeorando
    seguimientos = db.query(SeguimientoCultivo).filter(SeguimientoCultivo.id_usuario == usuario_id, SeguimientoCultivo.archivado_en.is_(None)).all()
    for seg in seguimientos:
        ultimo = db.query(RegistroSeguimiento).filter(RegistroSeguimiento.id_seguimiento == seg.id_seguimiento).order_by(RegistroSeguimiento.fecha.desc(), RegistroSeguimiento.id_registro.desc()).first()
        if not ultimo:
            continue
        ev = (ultimo.evolucion or "").lower()
        if "empeor" in ev:
            _crear_alerta(
                db, usuario_id=usuario_id, tipo="seguimiento", severidad="alta",
                titulo=f"Empeoramiento en {seg.planta}",
                mensaje=f"El seguimiento '{seg.nombre_ficha or seg.planta}' muestra evolución: {ultimo.evolucion}. Revisa tratamiento y considera nueva evaluación.",
                origen="seguimiento", referencia_tipo="seguimiento", referencia_id=seg.id_seguimiento,
            )
        elif "sin cambios" in ev:
            _crear_alerta(
                db, usuario_id=usuario_id, tipo="seguimiento", severidad="media",
                titulo=f"Sin mejoría en {seg.planta}",
                mensaje=f"El seguimiento '{seg.nombre_ficha or seg.planta}' no muestra cambios significativos. Verifica la aplicación del tratamiento.",
                origen="seguimiento", referencia_tipo="seguimiento", referencia_id=seg.id_seguimiento,
            )
        # Seguimiento antiguo sin registro reciente
        if ultimo.fecha and ultimo.fecha < datetime.utcnow() - timedelta(days=7):
            _crear_alerta(
                db, usuario_id=usuario_id, tipo="seguimiento", severidad="baja",
                titulo=f"Seguimiento pendiente: {seg.planta}",
                mensaje=f"Han pasado más de 7 días sin un nuevo registro para '{seg.nombre_ficha or seg.planta}'. Agrega una observación para mantener el historial.",
                origen="seguimiento", referencia_tipo="seguimiento", referencia_id=seg.id_seguimiento,
            )

    db.commit()
    despues = db.query(Alerta).filter(Alerta.usuario_id == usuario_id).count()
    return max(0, despues - antes)
