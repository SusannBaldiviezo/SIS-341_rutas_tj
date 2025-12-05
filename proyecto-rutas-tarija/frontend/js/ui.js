import { fetchComments, fetchRoute, fetchPOIs, fetchTrafficSegments } from "./api.js";
import {
  clearRoutes,
  drawRoute,
  initMap,
  onMapClick,
  renderSchoolAlerts,
  renderTrafficSegments,
  setMarker,
  isInsideSupportedBounds,
  getMarkerLatLng,
} from "./map.js";

initMap();

const btnRoute = document.getElementById("btn-route");
const btnComments = document.getElementById("btn-comments");
const btnReset = document.getElementById("btn-reset");
const btnTraffic = document.getElementById("btn-traffic");
const routeInfo = document.getElementById("route-info");
const commentsBox = document.getElementById("comments-box");
const modeSelect = document.getElementById("mode");
let cachedPois = [];

const DEFAULT_POIS = [
  { name: "Plaza Luis de Fuentes", lat: -21.53513, lon: -64.72957 },
  { name: "Mercado Central", lat: -21.53434, lon: -64.73095 },
  { name: "Parque Bolívar", lat: -21.52983, lon: -64.72375 },
  { name: "Plaza Sucre", lat: -21.5291, lon: -64.7311 },
  { name: "Hospital San Juan de Dios", lat: -21.5284, lon: -64.7325 },
  { name: "Terminal de Buses", lat: -21.5412, lon: -64.7319 },
];

async function populatePOIs() {
  try {
    const pois = await fetchPOIs();
    // Normaliza nombres/lat/lon desde la API
    const normalized = pois
      .map((p) => ({
        name: p.name || p.nombre || `${p.lat},${p.lon}`,
        lat: parseFloat(p.lat ?? p.latitude ?? p.latitud),
        lon: parseFloat(p.lon ?? p.lng ?? p.longitude ?? p.longitud),
        categoria: p.categoria || p.tipo || p.category,
        horario_pico: p.horario_pico || p.alerta_horas,
      }))
      .filter((p) => !Number.isNaN(p.lat) && !Number.isNaN(p.lon));
    cachedPois = normalized.filter((p) => isInsideSupportedBounds(p.lat, p.lon));
    if (!cachedPois.length) {
      cachedPois = DEFAULT_POIS.filter((p) => isInsideSupportedBounds(p.lat, p.lon));
    }
  } catch (err) {
    console.warn("Usando POIs por defecto:", err.message);
    cachedPois = DEFAULT_POIS.filter((p) => isInsideSupportedBounds(p.lat, p.lon));
  }
  renderSchoolAlerts(cachedPois, null);
}
populatePOIs();

btnRoute.addEventListener("click", async () => {
  const origin = getMarkerLatLng("origin") || { lat: NaN, lon: NaN };
  const destination = getMarkerLatLng("dest") || { lat: NaN, lon: NaN };
  const mode = modeSelect.value;
  const cost = "distancia"; // dijkstra a distancia

  if (
    Number.isNaN(origin.lat) ||
    Number.isNaN(origin.lon) ||
    Number.isNaN(destination.lat) ||
    Number.isNaN(destination.lon)
  ) {
    routeInfo.textContent = "Faltan coordenadas válidas. Elige POIs o marca en el mapa.";
    return;
  }
  if (origin.lat === destination.lat && origin.lon === destination.lon) {
    routeInfo.textContent = "Origen y destino son iguales. Elige dos puntos distintos.";
    return;
  }

  if (!isInsideSupportedBounds(origin.lat, origin.lon) || !isInsideSupportedBounds(destination.lat, destination.lon)) {
    routeInfo.textContent = "Los puntos deben estar dentro del área soportada (ver rectángulo en el mapa).";
    return;
  }

  routeInfo.textContent = "Calculando...";
  try {
    clearRoutes();
    const modesToRun = mode === "ambos" ? ["dijkstra", "astar"] : [mode];
    const costByMode = mode === "ambos" ? { dijkstra: "distancia", astar: "tiempo_trafico" } : { [mode]: "distancia" };
    const colors = { dijkstra: "#38bdf8", astar: "#f97316" };
    let summary = [];
    let errors = [];
    for (const m of modesToRun) {
      try {
        const data = await fetchRoute({
          origin,
        destination,
        mode: m,
        cost: costByMode[m] || cost,
      });
        const coords = data.steps.map((s) => [s.lat, s.lon]);
        drawRoute(coords, colors[m] || "#38bdf8");
        const distKm = (data.distance_m / 1000).toFixed(2);
        const time = data.estimated_minutes ? `${data.estimated_minutes.toFixed(1)} min` : "n/d";
        summary.push({ mode: m, text: `${m} (${costByMode[m] || cost}): ${distKm} km | ${time}` });
      } catch (err) {
        errors.push(`${m}: ${err.message}`);
      }
    }
    const parts = [];
    if (summary.length) {
      parts.push(
        summary
          .map((s) => {
            const color = s.mode === "astar" ? "#f97316" : "#38bdf8";
            return `<span style="color:${color};font-weight:600;">${s.text}</span>`;
          })
          .join(" &nbsp; ")
      );
    }
    if (errors.length) {
      parts.push(`<span style="color:#f97316;">${errors.join(" | ")}</span>`);
    }
    routeInfo.innerHTML = parts.join("<br/>") || "No se pudo calcular la ruta";
  } catch (err) {
    routeInfo.textContent = err.message;
  }
});

btnComments.addEventListener("click", async () => {
  commentsBox.textContent = "Cargando comentarios...";
  try {
    const data = await fetchComments();
    renderComments(data.comments || []);
  } catch (err) {
    commentsBox.textContent = err.message;
  }
});

btnReset.addEventListener("click", () => {
  clearRoutes();
  setMarker("origin", null, null);
  setMarker("dest", null, null);
  routeInfo.textContent = "";
  commentsBox.textContent = "";
  nextPoint = "origin";
});

// Selección manual en el mapa: clic -> alterna origen/destino
let nextPoint = "origin";
onMapClick((latlng) => {
  if (nextPoint === "origin") {
    setMarker("origin", latlng.lat, latlng.lng);
    nextPoint = "dest";
  } else {
    setMarker("dest", latlng.lat, latlng.lng);
    nextPoint = "origin";
  }
});

btnTraffic.addEventListener("click", async () => {
  routeInfo.textContent = "Cargando congestión...";
  try {
    const data = await fetchTrafficSegments();
    renderTrafficSegments(data.segments || []);
    const maxSeverity = data.segments?.length
      ? Math.max(...data.segments.map((s) => (s.severity === "alta" ? 2 : s.severity === "media" ? 1 : 0)))
      : null;
    const severityText = maxSeverity === 2 ? "alta" : maxSeverity === 1 ? "media" : "baja";
    routeInfo.textContent = `Zonas pintadas: ${data.segments?.length || 0} (severidad máx: ${severityText || "n/d"})`;
  } catch (err) {
    routeInfo.textContent = err.message;
  }
});

function renderComments(comments = []) {
  commentsBox.innerHTML = "";
  if (!comments.length) {
    commentsBox.textContent = "No hay comentarios disponibles.";
    return;
  }
  comments.forEach((text) => {
    const item = document.createElement("div");
    item.className = "comment-item";
    item.textContent = `• ${text}`;
    commentsBox.appendChild(item);
  });
}
