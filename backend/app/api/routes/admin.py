"""Endpoints del panel administrador: estadísticas globales y gestión de usuarios."""
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.database import get_db
from app.models.diagnosis import Diagnostico
from app.models.user import Usuario

router = APIRouter(prefix="/admin", tags=["Administrador"])


@router.get("/estadisticas")
def obtener_estadisticas(db: Session = Depends(get_db), _: Usuario = Depends(require_admin)):
    total_diagnosticos = db.query(func.count(Diagnostico.id)).scalar() or 0
    usuarios_activos = db.query(func.count(Usuario.id)).filter(Usuario.activo.is_(True)).scalar() or 0
    confianza_promedio = db.query(func.avg(Diagnostico.confianza)).scalar() or 0

    filas_enfermedades = (
        db.query(Diagnostico.enfermedad, func.count(Diagnostico.id).label("total"))
        .group_by(Diagnostico.enfermedad)
        .order_by(func.count(Diagnostico.id).desc())
        .all()
    )

    return {
        "total_diagnosticos": total_diagnosticos,
        "usuarios_activos": usuarios_activos,
        "confianza_promedio": round(float(confianza_promedio), 1),
        "enfermedades": [{"nombre": nombre, "total": total} for nombre, total in filas_enfermedades],
    }


@router.get("/usuarios")
def listar_usuarios_admin(db: Session = Depends(get_db), _: Usuario = Depends(require_admin)):
    usuarios = db.query(Usuario).all()
    resultado = []
    for u in usuarios:
        total_diagnosticos = db.query(func.count(Diagnostico.id)).filter(Diagnostico.usuario_id == u.id).scalar()
        resultado.append(
            {
                "nombre": u.nombre,
                "correo": u.correo,
                "diagnosticos": total_diagnosticos or 0,
                "activo": u.activo,
            }
        )
    return resultado
