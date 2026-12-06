"""Configuración de pruebas: base SQLite temporal y IA externa desactivada, ANTES de importar la app."""
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).parent))

_tmp = tempfile.mkdtemp(prefix="fitoscan_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["AI_API_URL"] = "http://flora.invalid/v1/chat/completions"
os.environ["AI_API_KEY"] = "clave-de-prueba"
os.environ["PLANT_FALLBACK_ENABLED"] = "false"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"
