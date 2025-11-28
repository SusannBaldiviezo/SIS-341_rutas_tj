# Troubleshooting rápido

## Backend no arranca / uvicorn no encontrado
- Activa el venv: `.\.venv\Scripts\Activate.ps1`.
- Instala deps: `pip install -r backend\requirements.txt`.
- Ejecuta desde la carpeta correcta: `cd backend` y `python -m uvicorn app:app --reload --port 8000`.
- Verifica: `curl http://127.0.0.1:8000/health`.

## Connection refused al backend
- Revisa la terminal de `uvicorn` por errores.
- Asegura que el puerto sea 8000 o ajusta `frontend/js/api.js`.
- Puerto ocupado: prueba `--port 8001` y actualiza `API_BASE`.

## Frontend no carga / ERR_ADDRESS_INVALID
- Corre el server con bind IPv4: `python -m http.server 5500 --bind 127.0.0.1`.
- Abre `http://127.0.0.1:5500` (no uses `http://[::]:5500`).
- Cambia de puerto si 5500 está ocupado.

## Ruta no encontrada en el backend
- `/` no existe; usa `/health` para probar.
- Para rutas, envía POST a `/route` con `origin/destination` y `mode`.

## Pip update warning
- Puedes ignorarlo o actualizar dentro del venv:
  ```powershell
  C:\Users\Susann\Documents\UCB\6-SEMESTRE\SISTEMAS INTELIGENTE\proyecto\proyecto-rutas-tarija\.venv\Scripts\python.exe -m pip install --upgrade pip
  ```
