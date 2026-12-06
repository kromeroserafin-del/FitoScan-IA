"""Pruebas enfocadas de endurecimiento de seguridad de la Fase 1."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import auth
from app.db.database import Base, get_db
from app.models.password_reset import CodigoRecuperacion  # noqa: F401


def crear_cliente():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5500", "http://127.0.0.1:5500"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    @app.middleware("http")
    async def cabeceras_seguras(request, call_next):
        respuesta = await call_next(request)
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["X-Frame-Options"] = "DENY"
        return respuesta

    app.include_router(auth.router, prefix="/api")

    def override_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return TestClient(app), engine


def test_login_repetido_devuelve_429():
    client, engine = crear_cliente()
    correo = "bloqueo-phase1@gmail.com"
    datos = {"nombre": "Prueba", "correo": correo, "password": "Clave1234!", "confirmar_password": "Clave1234!"}
    assert client.post("/api/auth/registro", json=datos).status_code == 201

    for _ in range(5):
        respuesta = client.post("/api/auth/login", json={"username": correo, "password": "incorrecta"})
        assert respuesta.status_code == 401

    bloqueado = client.post("/api/auth/login", json={"username": correo, "password": "incorrecta"})
    assert bloqueado.status_code == 429
    engine.dispose()


def test_preflight_autorizado_para_localhost_y_127():
    client, engine = crear_cliente()
    for origin in ("http://localhost:5500", "http://127.0.0.1:5500"):
        respuesta = client.options("/api/usuarios/me", headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        assert respuesta.status_code == 200
        assert "access-control-allow-origin" in respuesta.headers
    engine.dispose()


def test_app_principal_acepta_puerto_local_alternativo():
    from app.main import app

    with TestClient(app) as client:
        respuesta = client.options("/api/auth/login", headers={
            "Origin": "http://localhost:5501",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        origen_externo = client.options("/api/auth/login", headers={
            "Origin": "https://example.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
    assert respuesta.status_code == 200
    assert respuesta.headers["access-control-allow-origin"] == "http://localhost:5501"
    assert origen_externo.status_code == 400
    assert "access-control-allow-origin" not in origen_externo.headers


def test_cabeceras_seguras_presentes():
    client, engine = crear_cliente()

    @client.app.get("/prueba")
    def prueba():
        return {"ok": True}

    respuesta = client.get("/prueba")
    assert respuesta.headers["X-Content-Type-Options"] == "nosniff"
    assert respuesta.headers["X-Frame-Options"] == "DENY"
    engine.dispose()
