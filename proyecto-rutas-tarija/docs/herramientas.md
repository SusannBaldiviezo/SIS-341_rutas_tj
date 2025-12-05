# Herramientas y dependencias clave

## Backend y datos
- FastAPI + Uvicorn: exposición de endpoints REST.
- OSMnx + NetworkX: descarga del grafo OSM y cálculo de rutas (distancia/tiempo).
- pandas + numpy: carga y transformación de CSV/JSON.
- scikit-learn + TextBlob: conteo de palabras/bigramas y puntaje de sentimiento sencillo.
- python-dotenv: manejo de variables de entorno.
- Revisa versiones en `backend/requirements.txt`.

## Frontend
- HTML + CSS + JS vanilla.
- Leaflet 1.9.x para mapa y capas; CDN por defecto, con opción de copiar archivos locales si falla la descarga.

## Utilidades de desarrollo
- `python -m http.server` para servir el frontend.
- `data_processor.py` para convertir insumos a `data/processed/` (GeoJSON, tráfico, encuestas y POIs).

Consulta `backend/requirements.txt` para el detalle completo de paquetes Python.
