# Documentación del proyecto

Orden sugerido:
- `../README.md`: visión general.
- `configuracion.md`: entornos, puertos y rutas de trabajo.
- `herramientas.md`: stack y dependencias clave.
- `data.md`: insumos, grafo y convertidor.
- `guia-inicio.md`: pasos desde la terminal.
- `backend.md`: endpoints y ejecución del servidor (congestión uniforme, sin horario).
- `frontend.md`: servir la UI y configurar API_BASE (origen/destino solo con clic en el mapa).
- `troubleshooting.md`: errores comunes y soluciones rápidas.
- Nota: si no hay CSV/JSON de tráfico válido, el backend genera tráfico sintético penalizando zonas sensibles en horas pico; Dijkstra va por distancia y A* usa tiempos en modo “Ambos”.
