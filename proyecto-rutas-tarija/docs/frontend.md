# Frontend (Leaflet)

## Servir en local
```bash
cd frontend
python -m http.server 5500 --bind 127.0.0.1
```
Abre en el navegador: `http://127.0.0.1:5500`. Si el puerto 5500 está ocupado, usa otro (ej. 8081) y cambia la URL.

## Configurar API base
- Archivo: `frontend/js/api.js`
- Ajusta `API_BASE` si el backend usa otro host/puerto.

## Qué deberías ver
- Selector de modo, botones de ruta, congestión e insights de comentarios.
- Mapa centrado en Tarija con la polilínea de la ruta devuelta por el backend.
- Rectángulo amarillo que delimita el área soportada para búsquedas.
- Alertas en colegios/zona escolar si los POIs incluyen categoría `colegio/escuela` y su horario pico.

## Usar datos estáticos opcionales
- Puedes servir `data/processed/tarija_map.geojson` y `data/processed/puntos_interes.json` como archivos estáticos y cargarlos en Leaflet si quieres pintar el mapa/POIs sin pedirlos al backend.

## Fallback si falla el CDN de Leaflet
Si el mapa se ve gris o la consola marca error al cargar Leaflet desde CDN:
```powershell
mkdir vendor\leaflet
Invoke-WebRequest "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" -OutFile vendor\leaflet\leaflet.js
Invoke-WebRequest "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" -OutFile vendor\leaflet\leaflet.css
```
Luego en `frontend/index.html`:
```html
<link rel="stylesheet" href="vendor/leaflet/leaflet.css" />
<script src="vendor/leaflet/leaflet.js"></script>
<script type="module" src="js/ui.js"></script>
```

## Logs útiles
- En la consola donde corre `http.server` verás las peticiones del navegador.
- En devtools > Network verifica las llamadas a `http://127.0.0.1:8000/...`.

## Notas actuales
- Origen y destino se fijan solo haciendo clic en el mapa (primero origen, luego destino).
- No hay selector de hora: la congestión es uniforme.
