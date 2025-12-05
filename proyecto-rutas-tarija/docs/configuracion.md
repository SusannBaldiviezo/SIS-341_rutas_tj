# Configuración

## Requisitos previos
- Python 3.10+ instalado.
- Ubicación del proyecto: `proyecto-rutas-tarija/`.
- Acceso a internet la primera vez para instalar dependencias y descargar el grafo.

## Crear y activar el entorno
Windows (PowerShell):
```powershell
cd "C:\Users\Susann\Documents\UCB\6-SEMESTRE\SISTEMAS INTELIGENTE\proyecto\proyecto-rutas-tarija"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

Linux/macOS:
```bash
cd proyecto-rutas-tarija
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

## Puertos y rutas clave
- Backend: `uvicorn app:app --reload --port 8000` (en `backend/`). Si cambias el puerto, actualiza `frontend/js/api.js`.
- Frontend: `python -m http.server 5500 --bind 127.0.0.1` (en `frontend/`). Cambia el puerto si está ocupado.
- Datos: coloca insumos en `data/` y salidas procesadas en `data/processed/`.

## Notas útiles
- Si PowerShell bloquea la activación, usa `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
- Mantén el venv activo mientras ejecutes scripts o el servidor.
- El endpoint raíz `/` no existe; usa `/health` para validar el backend.
- Si publicas el frontend, ajusta CORS en `backend/app.py` (`allow_origins`) al dominio de tu sitio.
