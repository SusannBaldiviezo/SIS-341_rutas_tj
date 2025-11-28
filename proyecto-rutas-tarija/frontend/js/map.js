let map;
let routeLayers = [];
let markers = { origin: null, dest: null };
let tileLayer;
let clickHandler = null;
let alertLayers = [];
let trafficLayers = [];
let bboxRect = null;
let bboxControl = null;
let staticLayer = null;

const SUPPORTED_BBOX = {
  north: -21.5200,
  south: -21.5450,
  east: -64.7150,
  west: -64.7450,
};
// Límite más amplio (~10 km a la redonda del centro)
const FIXED_BOUNDS = {
  north: -21.44,
  south: -21.62,
  east: -64.64,
  west: -64.83,
};

export function initMap() {
  const tarijaCenter = [-21.5333, -64.7342];
  map = L.map("map", {
    center: tarijaCenter,
    zoom: 13,
    minZoom: 12,
    maxZoom: 18,
    dragging: true,
    scrollWheelZoom: true,
    doubleClickZoom: true,
    boxZoom: true,
    touchZoom: true,
    keyboard: true,
    zoomControl: true,
    maxBounds: [
      [FIXED_BOUNDS.south, FIXED_BOUNDS.west],
      [FIXED_BOUNDS.north, FIXED_BOUNDS.east],
    ],
    maxBoundsViscosity: 0.5,
  });

  // Capa base con calles (tiles OSM con fallback)
  const TILE_PRIMARY = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
  const TILE_FALLBACK = "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png";
  const ATTR_PRIMARY = "&copy; OpenStreetMap";
  const ATTR_FALLBACK = "&copy; OpenStreetMap, &copy; CARTO";

  tileLayer = L.tileLayer(TILE_PRIMARY, {
    maxZoom: 19,
    attribution: ATTR_PRIMARY,
  });
  tileLayer.on("tileerror", () => {
    map.removeLayer(tileLayer);
    tileLayer = L.tileLayer(TILE_FALLBACK, {
      maxZoom: 19,
      attribution: ATTR_FALLBACK,
    }).addTo(map);
  });
  tileLayer.addTo(map);

  map.on("click", (e) => {
    if (!isInsideSupportedBounds(e.latlng.lat, e.latlng.lng)) {
      return;
    }
    if (clickHandler) {
      clickHandler(e.latlng);
    }
  });

  drawSupportedArea();
}

export function drawSupportedArea() {
  const bounds = [
    [SUPPORTED_BBOX.south, SUPPORTED_BBOX.west],
    [SUPPORTED_BBOX.north, SUPPORTED_BBOX.east],
  ];

  // Dibuja el rectángulo de delimitación
  if (bboxRect) {
    map.removeLayer(bboxRect);
  }
  bboxRect = L.rectangle(bounds, {
    color: "#e11d48",
    weight: 4,
    fillColor: "#fcd34d",
    fillOpacity: 0.08,
    dashArray: "10 8",
    interactive: false,
    pane: "overlayPane",
  }).addTo(map);
  bboxRect.bringToFront();

  // Panel informativo
  if (!bboxControl) {
    const BBoxControl = L.Control.extend({
      onAdd: function () {
        const div = L.DomUtil.create("div", "bbox-control");
        div.innerHTML = `
          <div class="bbox-title">Área soportada</div>
          <div class="bbox-row">N: ${SUPPORTED_BBOX.north}</div>
          <div class="bbox-row">S: ${SUPPORTED_BBOX.south}</div>
          <div class="bbox-row">E: ${SUPPORTED_BBOX.east}</div>
          <div class="bbox-row">O: ${SUPPORTED_BBOX.west}</div>
        `;
        return div;
      },
    });
    bboxControl = new BBoxControl({ position: "topleft" });
    map.addControl(bboxControl);
  }
}

// Se desactiva el trazado interno estático para evitar líneas sobrepuestas

export function onMapClick(handler) {
  clickHandler = handler;
}

export function setMarker(type, lat, lon) {
  if (!isInsideSupportedBounds(lat, lon)) {
    return;
  }
  if (markers[type]) {
    markers[type].remove();
    markers[type] = null;
  }
  if (lat === null || lon === null) return;
  const color = type === "origin" ? "#22d3ee" : "#8b5cf6";
  markers[type] = L.circleMarker([lat, lon], {
    radius: 9,
    color,
    fillColor: color,
    fillOpacity: 0.9,
  }).addTo(map);
}

export function getMarkerLatLng(type) {
  if (!markers[type]) return null;
  const ll = markers[type].getLatLng();
  return { lat: ll.lat, lon: ll.lng };
}

export function clearRoutes() {
  routeLayers.forEach((l) => l.remove());
  routeLayers = [];
}

export function drawRoute(coords, color = "#38bdf8") {
  if (!coords || !coords.length) return;
  const routeLayer = L.polyline(coords, {
    color,
    weight: 5,
    opacity: 0.85,
    dashArray: color === "#f97316" ? "8 8" : null, // A* dashed to diferenciar
  }).addTo(map);
  routeLayers.push(routeLayer);
  if (routeLayer.getBounds().isValid()) {
    map.fitBounds(routeLayer.getBounds(), { padding: [40, 40] });
  }
}

export function renderSchoolAlerts(pois = [], hourStr = null) {
  alertLayers.forEach((l) => l.remove());
  alertLayers = [];
  const targetMinutes = parseTimeToMinutes(hourStr);

  const schools = pois.filter(isSchoolLike);
  schools.forEach((s) => {
    const lat = parseFloat(s.lat ?? s.latitude ?? s.latitud);
    const lon = parseFloat(s.lon ?? s.lng ?? s.longitude ?? s.longitud);
    if (Number.isNaN(lat) || Number.isNaN(lon)) return;

    const peakWindow = s.alerta_horas || s.horario_pico || s.ventana_horaria;
    if (targetMinutes !== null && peakWindow && !isInWindow(targetMinutes, peakWindow)) {
        return;
    }

    const marker = L.circleMarker([lat, lon], {
      radius: 9,
      color: "#f59e0b",
      fillColor: "#f59e0b",
      fillOpacity: 0.9,
    }).addTo(map);
    const label = `Colegio / zona escolar${peakWindow ? ` · pico ${peakWindow}` : ""}`;
    marker.bindTooltip(label, { permanent: false, direction: "top" });
    alertLayers.push(marker);
  });
}

export function renderTrafficSegments(segments = []) {
  trafficLayers.forEach((l) => l.remove());
  trafficLayers = [];
  segments.forEach((seg) => {
    const coords = seg.coords?.map((c) => [c[0], c[1]]);
    if (!coords || coords.length < 2) return;
    const color = seg.severity === "alta" ? "#ef4444" : seg.severity === "media" ? "#f59e0b" : "#22c55e";
    const layer = L.polyline(coords, {
      color,
      weight: 4,
      opacity: 0.9,
    }).addTo(map);
    layer.bindTooltip(
      `Velocidad ~${seg.speed_kmh?.toFixed ? seg.speed_kmh.toFixed(1) : seg.speed_kmh} km/h (${seg.severity})`,
      { direction: "top" }
    );
    trafficLayers.push(layer);
  });
  if (trafficLayers.length) {
    const group = L.featureGroup(trafficLayers);
    map.fitBounds(group.getBounds(), { padding: [30, 30] });
  }
}

export function isInsideSupportedBounds(lat, lon) {
  return (
    lat <= SUPPORTED_BBOX.north &&
    lat >= SUPPORTED_BBOX.south &&
    lon >= SUPPORTED_BBOX.west &&
    lon <= SUPPORTED_BBOX.east
  );
}

export function getSupportedBBox() {
  return { ...SUPPORTED_BBOX };
}

function isSchoolLike(poi) {
  const name = `${poi.name || poi.nombre || ""}`.toLowerCase();
  const cat = `${poi.categoria || poi.tipo || poi.category || ""}`.toLowerCase();
  return cat.includes("colegio") || cat.includes("escuela") || name.includes("colegio") || name.includes("escuela");
}

function parseTimeToMinutes(val) {
  if (!val || typeof val !== "string") return null;
  const [h, m] = val.split(":").map((x) => parseInt(x, 10));
  if (Number.isNaN(h) || Number.isNaN(m)) return null;
  if (h < 0 || h > 23 || m < 0 || m > 59) return null;
  return h * 60 + m;
}

function isInWindow(targetMinutes, windowStr) {
  if (!windowStr) return true;
  const parts = windowStr.split("-");
  if (parts.length !== 2) return true;
  const start = parseTimeToMinutes(parts[0]);
  const end = parseTimeToMinutes(parts[1]);
  if (start === null || end === null) return true;
  return targetMinutes >= start && targetMinutes <= end;
}
