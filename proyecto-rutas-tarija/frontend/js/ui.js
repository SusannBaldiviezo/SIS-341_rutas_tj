import { fetchNLPInsights, fetchRoute, fetchPOIs, fetchTrafficSegments } from "./api.js";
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
const btnNLP = document.getElementById("btn-nlp");
const btnReset = document.getElementById("btn-reset");
const btnTraffic = document.getElementById("btn-traffic");
const routeInfo = document.getElementById("route-info");
const nlpInfo = document.getElementById("nlp-info");
const poiOrigin = document.getElementById("poi-origin");
const poiDest = document.getElementById("poi-dest");
const modeSelect = document.getElementById("mode");
const hourInput = document.getElementById("search-hour");
let cachedPois = [];

const DEFAULT_POIS = [
  { name: "Plaza Luis de Fuentes", lat: -21.53513, lon: -64.72957 },
  { name: "Mercado Central", lat: -21.53434, lon: -64.73095 },
  { name: "Parque Bolívar", lat: -21.52983, lon: -64.72375 },
];

async function populatePOIs() {
  let pois = DEFAULT_POIS;
  try {
    pois = await fetchPOIs();
  } catch (err) {
    console.warn("Usando POIs por defecto:", err.message);
  }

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

  cachedPois = normalized;
  renderSchoolAlerts(cachedPois, hourInput.value);

  [poiOrigin, poiDest].forEach((sel) => {
    normalized.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = `${p.lat},${p.lon}`;
      opt.textContent = p.name;
      sel.appendChild(opt);
    });
  });

  // Preselecciona dos POIs distintos si hay
  if (normalized.length >= 2) {
    poiOrigin.selectedIndex = 0;
    poiDest.selectedIndex = 1;
    // Marca en el mapa los POIs iniciales
    const [olat, olon] = poiOrigin.value.split(",").map(parseFloat);
    const [dlat, dlon] = poiDest.value.split(",").map(parseFloat);
    setMarker("origin", olat, olon);
    setMarker("dest", dlat, dlon);
    nextPoint = "origin"; // click siguiente vuelve a origin/dest alternado
  }
}
populatePOIs();

function pickCoords(poiSelect, markerType) {
  const poiVal = poiSelect.value;
  if (poiVal) {
    const [lat, lon] = poiVal.split(",").map(parseFloat);
    return { lat, lon };
  }
  const markerPos = getMarkerLatLng(markerType);
  if (markerPos) return markerPos;
  // fallback: si hay opciones en el select, toma la primera válida
  if (poiSelect.options.length > 1) {
    const [lat, lon] = poiSelect.options[1].value.split(",").map(parseFloat); // ignora placeholder
    return { lat, lon };
  }
  return { lat: NaN, lon: NaN };
}

function handlePoiChange(selectEl, markerType) {
  const poiVal = selectEl.value;
  if (poiVal) {
    const [lat, lon] = poiVal.split(",").map(parseFloat);
    setMarker(markerType, lat, lon);
  } else {
    setMarker(markerType, null, null);
  }
}

poiOrigin.addEventListener("change", () => handlePoiChange(poiOrigin, "origin"));
poiDest.addEventListener("change", () => handlePoiChange(poiDest, "dest"));

btnRoute.addEventListener("click", async () => {
  const origin = pickCoords(poiOrigin, "origin");
  const destination = pickCoords(poiDest, "dest");
  const mode = modeSelect.value;
  const cost = "distancia"; // dijkstra a distancia
  const hour = hourInput.value || null;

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
    for (const m of modesToRun) {
      const data = await fetchRoute({
        origin,
        destination,
        mode: m,
        cost: costByMode[m] || cost,
        hour,
      });
      const coords = data.steps.map((s) => [s.lat, s.lon]);
      drawRoute(coords, colors[m] || "#38bdf8");
      const distKm = (data.distance_m / 1000).toFixed(2);
      const time = data.estimated_minutes
        ? `${data.estimated_minutes.toFixed(1)} min`
        : "n/d";
      summary.push(`${m} (${costByMode[m] || cost}): ${distKm} km | ${time}`);
    }
    routeInfo.innerHTML = summary
      .map((s, idx) => {
        const color = modesToRun[idx] === "astar" ? "#f97316" : "#38bdf8";
        return `<span style="color:${color};font-weight:600;">${s}</span>`;
      })
      .join(" &nbsp; ");
  } catch (err) {
    routeInfo.textContent = err.message;
  }
});

btnNLP.addEventListener("click", async () => {
  nlpInfo.textContent = "Analizando...";
  try {
    const data = await fetchNLPInsights();
    nlpInfo.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    nlpInfo.textContent = err.message;
  }
});

btnReset.addEventListener("click", () => {
  clearRoutes();
  setMarker("origin", null, null);
  setMarker("dest", null, null);
  poiOrigin.value = "";
  poiDest.value = "";
  hourInput.value = "08:00";
  routeInfo.textContent = "";
  nlpInfo.textContent = "";
  nextPoint = "origin";
});

// Selección manual en el mapa: clic -> alterna origen/destino
let nextPoint = "origin";
onMapClick((latlng) => {
  if (nextPoint === "origin") {
    setMarker("origin", latlng.lat, latlng.lng);
    poiOrigin.value = "";
    nextPoint = "dest";
  } else {
    setMarker("dest", latlng.lat, latlng.lng);
    poiDest.value = "";
    nextPoint = "origin";
  }
});

hourInput.addEventListener("change", () => {
  renderSchoolAlerts(cachedPois, hourInput.value);
});

btnTraffic.addEventListener("click", async () => {
  routeInfo.textContent = "Cargando congestión...";
  try {
    const data = await fetchTrafficSegments(hourInput.value || null);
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
