const API_BASE = "http://127.0.0.1:8000";

export async function fetchRoute({ origin, destination, mode, cost, hour }) {
  const res = await fetch(`${API_BASE}/route`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin, destination, mode, cost, hour }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Error calculando ruta");
  }
  return res.json();
}

export async function fetchNLPInsights() {
  const res = await fetch(`${API_BASE}/nlp-insights`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Error obteniendo insights");
  }
  return res.json();
}

export async function fetchPOIs() {
  const res = await fetch(`${API_BASE}/pois`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "No se pudieron cargar POIs");
  }
  return res.json();
}

export async function fetchTrafficSegments(hour) {
  const url = hour ? `${API_BASE}/traffic-zones?hour=${encodeURIComponent(hour)}` : `${API_BASE}/traffic-zones`;
  const res = await fetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "No se pudieron cargar zonas de tráfico");
  }
  return res.json();
}
