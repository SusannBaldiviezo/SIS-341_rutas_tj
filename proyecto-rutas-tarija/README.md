# Proyecto Rutas Tarija

Aplicación para calcular y visualizar rutas óptimas en el centro de Tarija, con estimación por distancia o tiempo con tráfico y un módulo rápido de insights de encuestas.

## Arquitectura rápida
- Backend: FastAPI + OSMnx/NetworkX para grafo, cálculo de rutas y PLN ligero.
- Datos: `data/tarija_centro.graphml` como grafo base, CSV/JSON de tráfico y encuestas, convertidor `data_processor.py` hacia `data/processed/`.
- Frontend: HTML + Leaflet + JS para mapa, selección de puntos, modos de ruta e insights.
- Rutas: por defecto usa distancia; en modo “Ambos” la segunda ruta (A*) se guía por tiempos si hay tráfico cargado. Si no hay CSV/JSON válido, el backend genera tráfico sintético penalizando zonas de hospitales/colegios/plazas en horas pico.

## Documentación
- Configuración de entornos y puertos: `docs/configuracion.md`
- Herramientas y dependencias clave: `docs/herramientas.md`
- Datos de entrada y convertidor: `docs/data.md`
- Guía desde la terminal: `docs/guia-inicio.md`
- Backend (endpoints y ejecución): `docs/backend.md`
- Frontend (servido estático y API): `docs/frontend.md`
- Problemas comunes: `docs/troubleshooting.md`

## Inicio exprés
1) Crea y activa el venv según `docs/configuracion.md`.
2) Genera el grafo con OSMnx (bbox sugerida en `docs/data.md`).
3) Levanta backend y frontend siguiendo `docs/guia-inicio.md`.
4) En el frontend solo se marcan origen/destino haciendo clic en el mapa (no hay selects) y la congestión es uniforme (sin horario).
