# Backend (FastAPI)

## Arranque rápido
Con el venv activo (ver `docs/configuracion.md`):
```bash
cd backend
python -m uvicorn app:app --reload --port 8000
```
Salud:
```bash
curl http://127.0.0.1:8000/health
```

## Endpoints
- `GET /health`
- `POST /route`
  ```json
  {
    "origin": {"lat": -21.5330, "lon": -64.7315},
    "destination": {"lat": -21.5355, "lon": -64.7260},
    "mode": "dijkstra",          // dijkstra o astar
    "cost": "distancia",         // en modo Ambos, A* usa tiempo_trafico si hay datos
    "hour": "08:00"              // opcional, HH:MM para tráfico sintético o CSV
  }
  ```
- `GET /nlp-insights`
- `GET /pois`
- `GET /map-geojson`

## Notas
- El endpoint raíz `/` no existe; usa `/health` para validar disponibilidad.
- Si cambias el puerto, ajusta `frontend/js/api.js`.
- Tráfico: si `data/tarija_trafico.csv` no existe o sus `edge_u/edge_v` no coinciden con el grafo, el backend genera tráfico sintético penalizando aristas cerca de hospitales/colegios/plazas en picos (08–10, 12–14, 19–20). En modo “Ambos”, A* usa esos tiempos; Dijkstra queda en distancia.
- Solo se aceptan puntos dentro del bbox soportado (centro de Tarija); fuera de él responde 400.
