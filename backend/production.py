from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.main import app

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# Conservar el endpoint de estado en otra ruta.
for route in app.routes:
    if getattr(route, "path", None) == "/":
        app.routes.remove(route)
        break

@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(FRONTEND_DIR / "index.html")

app.mount(
    "/",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend"
)