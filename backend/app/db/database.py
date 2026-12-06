"""Conexión SQLAlchemy a PostgreSQL y utilidades de sesión."""
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

_url = settings.DATABASE_URL
_connect_args = {}
if _url.startswith("sqlite:///./"):
    # Ruta relativa a la carpeta backend/, sin depender de desde dónde se ejecute uvicorn
    _backend_dir = Path(__file__).resolve().parents[2]
    _url = "sqlite:///" + str(_backend_dir / _url[len("sqlite:///./"):]).replace("\\", "/")
if _url.startswith("sqlite"):
    _connect_args = {"check_same_thread": False}

engine = create_engine(_url, pool_pre_ping=True, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


_COLUMNAS_NUEVAS = {
    "SEGUIMIENTO_CULTIVO": {"archivo_imagen": "VARCHAR(255)"},
    "TRATAMIENTOS": {
        "id_seguimiento": "INTEGER",
        "id_registro": "INTEGER",
        "observaciones": "TEXT",
    },
    "usuarios": {"celular": "VARCHAR(30)"},
    "diagnosticos": {
        "archivo_imagen": "VARCHAR(255)",
        "archivo_mascara_binaria": "VARCHAR(255)",
        "archivo_mascara": "VARCHAR(255)",
        "advertencias": "JSON",
        "estado": "VARCHAR(30)",
        "confianza_planta": "FLOAT",
        "confianza_enfermedad": "FLOAT",
        "nombre_cientifico": "VARCHAR(150)",
        "fuente_planta": "VARCHAR(40)",
        "fuente_diagnostico": "VARCHAR(30)",
        "version_modelo": "VARCHAR(60)",
        "area_afectada": "FLOAT",
        "metodo_segmentacion": "VARCHAR(30)",
        "version_segmentacion": "VARCHAR(60)",
    },
    "SEGUIMIENTOS": {
        "archivado_en": "TIMESTAMP",
        "proxima_revision": "DATE",
        "area_inicial": "FLOAT",
        "metodo_area_inicial": "VARCHAR(30)",
        "archivo_mascara_inicial": "VARCHAR(255)",
        "nombre_ficha": "VARCHAR(150)",
        "variedad": "VARCHAR(120)",
        "ubicacion": "VARCHAR(255)",
        "latitud": "FLOAT",
        "longitud": "FLOAT",
        "fecha_siembra": "DATE",
        "notas_cultivo": "TEXT",
        "estado_ficha": "VARCHAR(30)",
    },
    "REGISTROS_SEGUIMIENTO": {
        "foto_equivalente": "BOOLEAN",
        "area_afectada": "FLOAT",
        "metodo_area": "VARCHAR(30)",
        "archivo_mascara": "VARCHAR(255)",
    },
    "consultas_chatbot": {
        "intencion": "VARCHAR(30)", "confianza_intencion": "FLOAT",
        "diagnostico_id": "INTEGER REFERENCES diagnosticos(id)",
        "cultivo_id": 'INTEGER REFERENCES "SEGUIMIENTOS"(id_seguimiento)',
        "contexto": "JSON",
    },
}


def asegurar_columnas() -> None:
    """create_all no altera tablas existentes: agrega las columnas nuevas a bases ya creadas."""
    insp = inspect(engine)
    with engine.begin() as conn:
        for tabla, columnas in _COLUMNAS_NUEVAS.items():
            if not insp.has_table(tabla):
                continue
            existentes = {c["name"] for c in insp.get_columns(tabla)}
            for nombre, tipo in columnas.items():
                if nombre not in existentes:
                    nombre_tabla = engine.dialect.identifier_preparer.quote(tabla)
                    conn.execute(text(f"ALTER TABLE {nombre_tabla} ADD COLUMN {nombre} {tipo}"))


def get_db():
    """Dependencia de FastAPI que provee una sesión de base de datos por request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
