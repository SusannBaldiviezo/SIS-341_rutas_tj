# Guía desde la terminal

Pasos esenciales para levantar todo en local. Prepara el entorno antes de iniciar (`docs/configuracion.md`).

## 1) Preparar entorno
Activa el venv y las dependencias (ver comandos en `docs/configuracion.md`).

## 2) Obtener el grafo
En `backend/`, ejecuta el snippet de `docs/data.md` con OSMnx para generar `data/tarija_centro.graphml` usando el bbox sugerido.

## 3) (Opcional) Procesar datos
Desde la raíz, con el venv activo:
```bash
python data_processor.py
```
Genera `data/processed/` (GeoJSON, tráfico procesado, encuestas y POIs).

## 4) Levantar backend
```bash
cd backend
python -m uvicorn app:app --reload --port 8000
```
Prueba salud:
```bash
curl http://127.0.0.1:8000/health
```

## 5) Levantar frontend
En otra terminal:
```bash
cd frontend
python -m http.server 5500 --bind 127.0.0.1
```
Abre `http://127.0.0.1:5500`. Si cambias el puerto, ajusta `frontend/js/api.js`.

## 6) Probar la app
- UI: marca origen y destino en el mapa (clic alterna origen/destino) y modo `distancia` o `tiempo_trafico`. Debe dibujar la polilínea.
- Insights: botón “Insights de encuestas” retorna JSON con conteos y sentimiento simple.

## 7) Sustituir datos de ejemplo
- Reemplaza `data/tarija_trafico.csv` y `data/tarija_encuestas.csv` por tus insumos respetando columnas.
- Si usas `data/processed/trafico_data.json`, adapta `backend/utils.py::load_traffic_data`.

## 8) Si algo falla
Consulta `docs/troubleshooting.md` para errores comunes (uvicorn, puertos, address invalid, pip).
