"""Endpoints de autenticación: registro, login, recuperación de contraseña y emisión de JWT."""
import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import get_db
from app.models.password_reset import CodigoRecuperacion
from app.models.user import Usuario
from app.schemas.auth import (
    LoginRequest,
    RecuperarRequest,
    RegistroRequest,
    RestablecerRequest,
    TokenResponse,
)
from app.services.email_service import enviar_correo

logger = logging.getLogger("fitoscan.auth")
router = APIRouter(prefix="/auth", tags=["Autenticación"])

PASSWORD_MIN = 8
MAX_INTENTOS_CODIGO = 5
MAX_INTENTOS_LOGIN = 5
VENTANA_LOGIN_MINUTOS = 15
_intentos_login: dict[str, list[datetime]] = {}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CELULAR_RE = re.compile(r"^\+?[0-9 \-]{7,20}$")


def _error(detalle: str, codigo: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalle)


def _validar_password(password: str, confirmar: str) -> None:
    if len(password) < PASSWORD_MIN:
        raise _error(f"La contraseña debe tener al menos {PASSWORD_MIN} caracteres")
    if password != confirmar:
        raise _error("Las contraseñas no coinciden")


def _token_para(usuario: Usuario) -> TokenResponse:
    token = create_access_token({"sub": usuario.correo, "rol": usuario.rol})
    return TokenResponse(access_token=token, user=usuario)


def _hash_codigo(usuario_id: int, codigo: str) -> str:
    return hashlib.sha256(f"{usuario_id}:{codigo}:{settings.SECRET_KEY}".encode()).hexdigest()


@router.post("/registro", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def registro(datos: RegistroRequest, db: Session = Depends(get_db)):
    nombre = datos.nombre.strip()
    correo = datos.correo.strip().lower()
    celular = (datos.celular or "").strip() or None

    if len(nombre) < 2:
        raise _error("Ingresa tu nombre")
    if not _EMAIL_RE.match(correo):
        raise _error("Ingresa un correo válido")
    if celular and not _CELULAR_RE.match(celular):
        raise _error("El celular solo puede tener números, espacios, guiones y el prefijo +")
    _validar_password(datos.password, datos.confirmar_password)

    if db.query(Usuario).filter(func.lower(Usuario.correo) == correo).first():
        raise _error("Ese correo ya está registrado", status.HTTP_409_CONFLICT)

    usuario = Usuario(
        nombre=nombre,
        correo=correo,
        celular=celular,
        password_hash=hash_password(datos.password),
        rol="usuario",
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return _token_para(usuario)


@router.post("/login", response_model=TokenResponse)
def login(datos: LoginRequest, db: Session = Depends(get_db)):
    identificador = datos.username.strip().lower()
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    recientes = [marca for marca in _intentos_login.get(identificador, [])
                 if marca > ahora - timedelta(minutes=VENTANA_LOGIN_MINUTOS)]
    if len(recientes) >= MAX_INTENTOS_LOGIN:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos fallidos. Espera antes de volver a iniciar sesión.",
        )

    candidatos = (
        db.query(Usuario)
        .filter(or_(func.lower(Usuario.correo) == identificador, func.lower(Usuario.nombre) == identificador))
        .all()
    )
    usuario = next((u for u in candidatos if verify_password(datos.password, u.password_hash)), None)

    if not usuario:
        recientes.append(ahora)
        _intentos_login[identificador] = recientes
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas")

    _intentos_login.pop(identificador, None)

    if not usuario.activo:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuario inactivo")

    return _token_para(usuario)


@router.post("/recuperar")
def solicitar_recuperacion(datos: RecuperarRequest, db: Session = Depends(get_db)):
    """Genera un código de 6 dígitos y lo envía por correo (o lo muestra en modo desarrollo)."""
    correo = datos.correo.strip().lower()
    respuesta = {
        "mensaje": "Si el correo está registrado, recibirás un código de recuperación.",
        "codigo_dev": None,
    }
    usuario = db.query(Usuario).filter(func.lower(Usuario.correo) == correo).first()
    if not usuario or not usuario.activo:
        return respuesta

    db.query(CodigoRecuperacion).filter(
        CodigoRecuperacion.usuario_id == usuario.id, CodigoRecuperacion.usado.is_(False)
    ).update({"usado": True})

    codigo = f"{secrets.randbelow(1_000_000):06d}"
    db.add(CodigoRecuperacion(
        usuario_id=usuario.id,
        codigo_hash=_hash_codigo(usuario.id, codigo),
        expira_en=datetime.utcnow() + timedelta(minutes=settings.RESET_CODE_MINUTES),
    ))
    db.commit()

    enviado = enviar_correo(
        usuario.correo,
        "FitoScan: código para recuperar tu contraseña",
        f"Hola {usuario.nombre},\n\nTu código de recuperación es: {codigo}\n"
        f"Vence en {settings.RESET_CODE_MINUTES} minutos. Si no lo solicitaste, ignora este mensaje.\n",
    )
    if not enviado and settings.PASSWORD_RESET_DEV_MODE:
        logger.warning("[DESARROLLO] Código de recuperación para %s: %s", usuario.correo, codigo)
        respuesta["codigo_dev"] = codigo
    return respuesta


@router.post("/restablecer")
def restablecer_password(datos: RestablecerRequest, db: Session = Depends(get_db)):
    _validar_password(datos.password, datos.confirmar_password)
    invalido = _error("El código es incorrecto o ya venció")

    correo = datos.correo.strip().lower()
    usuario = db.query(Usuario).filter(func.lower(Usuario.correo) == correo).first()
    if not usuario:
        raise invalido

    registro_codigo = (
        db.query(CodigoRecuperacion)
        .filter(
            CodigoRecuperacion.usuario_id == usuario.id,
            CodigoRecuperacion.usado.is_(False),
            CodigoRecuperacion.expira_en > datetime.utcnow(),
        )
        .order_by(CodigoRecuperacion.creado_en.desc())
        .first()
    )
    if not registro_codigo:
        raise invalido

    registro_codigo.intentos += 1
    if not hmac.compare_digest(registro_codigo.codigo_hash, _hash_codigo(usuario.id, datos.codigo.strip())):
        if registro_codigo.intentos >= MAX_INTENTOS_CODIGO:
            registro_codigo.usado = True
        db.commit()
        raise invalido

    registro_codigo.usado = True
    usuario.password_hash = hash_password(datos.password)
    db.commit()
    return {"mensaje": "Contraseña actualizada. Ya puedes iniciar sesión."}
