# Datos y convertidor (data_processor.py)

## Insumos obligatorios
- `data/tarija_centro.graphml`: grafo del centro de Tarija generado con OSMnx.
- `data/tarija_trafico.csv`: tramos con información de tráfico (ej. columnas `u,v,key,trafico_mañana_pico,tiempo_mañana_pico,...,length` o `edge_u,edge_v,avg_speed_kmh` según tu esquema).
- `data/tarija_encuestas.csv`: respuestas abiertas (`id,fecha,pregunta_abierta,calles_mencionadas,sentimiento,calificaciones,hora_habitual`).
- `data/tarija_puntos_interes.csv`: incluido en el repo.
  - Para alertas en colegios, añade columnas `categoria=colegio` y `horario_pico` (ej. `12:00-13:00`) en los POIs correspondientes.

## Cómo crear datos de tráfico desde encuestas
Las personas no reportan velocidades; pregunta por calles y horarios de mayor congestión:
- Ejemplos de preguntas:  
  - “En la calle Domingo Paz, ¿en qué horarios el tráfico es insoportable?”  
  - “¿Por qué calles evitas pasar en hora pico?”  
  - “¿Qué tramo evitarías entre 07:00-09:00 / 12:00-13:00 / 18:00-19:30?”
- Transforma las respuestas en un CSV con columnas recomendadas:
  - `edge_u, edge_v`: nodos del grafo que representan el tramo (usa OSMnx para mapear calle a aristas).
  - `timestamp` (HH:MM) o `hora_inicio` + `hora_fin`: hora pico declarada.
  - `congestion_level` (1-5) **o** `avg_speed_kmh` estimada si la tienes.
  - Opcional: `length` si quieres guardar la longitud del tramo.
- El backend usa `timestamp`/`hora_inicio`/`hora_fin` para elegir el registro más cercano a la hora solicitada. Si solo hay `congestion_level`, penaliza la velocidad base (mínimo 8 km/h); si hay `avg_speed_kmh`, la usa directamente.

## Descargar el grafo del centro
Bounding box sugerido:
- north: `-21.5200`
- south: `-21.5450`
- east: `-64.7150`
- west: `-64.7450`

Script de ejemplo (ejecuta con el venv activo):
```python
from pathlib import Path
from utils import download_tarija_centro_graphml

bbox = {"north": -21.5200, "south": -21.5450, "east": -64.7150, "west": -64.7450}
download_tarija_centro_graphml(Path("../data/tarija_centro.graphml"), bbox)
print("Listo grafo en data/tarija_centro.graphml")
```

## Ejecutar el convertidor
Requiere el venv activo (ver `docs/configuracion.md`). Desde la raíz:
```bash
python data_processor.py
```
Salidas en `data/processed/`:
- `tarija_map.geojson`, `tarija_nodes.json`
- `trafico_data.json`
- `encuestas_procesadas.json`, `encuestas_stats.json`
- `puntos_interes.json`

Mapa estático:
- El script ahora recorta el grafo a la zona central (3-4 barrios) y copia `tarija_map.geojson` a `frontend/static/` para usarlo sin backend.
- Si sirves el frontend desde su carpeta (`python -m http.server 5500` en `frontend/`), `frontend/static/tarija_map.geojson` queda accesible; si sirves desde la raíz, también podrás usar `data/processed/tarija_map.geojson`.

Si `tarija_centro.graphml` está vacío o falta, el script lo reporta y no genera GeoJSON.

## Uso en la aplicación
- Backend: usa el `.graphml` y `data/tarija_trafico.csv` para los pesos. Si no hay CSV/JSON válido o sus `edge_u/edge_v` no matchean el grafo, genera tráfico sintético penalizando zonas cercanas a hospitales/colegios/plazas en horas pico (08–10, 12–14, 19–20). En modo “Ambos”, A* usa estos tiempos; Dijkstra queda en distancia.
- Frontend: consume el backend para rutas; opcionalmente puedes servir `data/processed/tarija_map.geojson` y `puntos_interes.json` como archivos estáticos en Leaflet.

## Ejemplo de escenarios de tráfico
- El `data/processed/trafico_data.json` de muestra define dos escenarios (`manana_pico` y `valle`) con tiempos distintos por tramo.
- Si el backend usa ese JSON para los pesos de tiempo, la ruta óptima cambiará según el escenario (p. ej. un tramo tarda 5.5 min en pico y 2.2 min en valle).
- Modifica `/route` para cargar `trafico_data.json` y ver cómo el preprocesamiento del CSV a JSON altera los caminos elegidos.

## Ejecutar en Colab (opcional)
```python
!pip install osmnx networkx pandas
!python data_processor.py  # o importar y llamar convert_colab_data_to_web()
```
Descarga luego `data/processed/` y cópiala al repo local si la necesitas.
