"""Esquemas Pydantic para autenticación y usuarios."""
from pydantic import BaseModel, ConfigDict, EmailStr


class LoginRequest(BaseModel):
    username: str
    password: str


class UsuarioBase(BaseModel):
    nombre: str
    correo: EmailStr
    rol: str = "usuario"


class UsuarioCreate(UsuarioBase):
    password: str


class RegistroRequest(BaseModel):
    nombre: str
    correo: str
    celular: str | None = None
    password: str
    confirmar_password: str


class RecuperarRequest(BaseModel):
    correo: str


class RestablecerRequest(BaseModel):
    correo: str
    codigo: str
    password: str
    confirmar_password: str


class UsuarioOut(UsuarioBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activo: bool
    celular: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UsuarioOut
