"""Endpoints de alertas automáticas."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.models.alert import Alerta
from app.models.user import Usuario
from app.schemas.alert import AlertaOut, AlertasResumenOut
from app.services.alert_service import generar_alertas_usuario

router = APIRouter(prefix="/alertas", tags=["Alertas"])


@router.get("", response_model=AlertasResumenOut)
def listar_alertas(
    generar: bool = True,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_current_user),
):
    if generar:
        generar_alertas_usuario(db, usuario.id)
    alertas = db.query(Alerta).filter(Alerta.usuario_id == usuario.id, Alerta.activa.is_(True)).order_by(Alerta.creada_en.desc()).limit(100).all()
    no_leidas = sum(1 for a in alertas if not a.leida)
    return AlertasResumenOut(
        total=len(alertas),
        no_leidas=no_leidas,
        alertas=[AlertaOut.model_validate(a, from_attributes=True) for a in alertas],
    )


@router.post("/{id_alerta}/leer", response_model=AlertaOut)
def marcar_leida(id_alerta: int, db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    alerta = db.query(Alerta).filter(Alerta.id_alerta == id_alerta, Alerta.usuario_id == usuario.id).first()
    if not alerta:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    alerta.leida = True
    db.commit()
    db.refresh(alerta)
    return AlertaOut.model_validate(alerta, from_attributes=True)


@router.post("/leer-todas")
def marcar_todas_leidas(db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    db.query(Alerta).filter(Alerta.usuario_id == usuario.id, Alerta.leida.is_(False)).update({Alerta.leida: True})
    db.commit()
    return {"ok": True}
