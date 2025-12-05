const API_BASE = "http://127.0.0.1:8000";

export async function fetchRoute({ origin, destination, mode, cost, hour, slot }) {
  const res = await fetch(`${API_BASE}/route`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin, destination, mode, cost, hour, slot }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Error calculando ruta");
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

export async function fetchTrafficSegments() {
  const url = `${API_BASE}/traffic-zones`;
  const res = await fetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "No se pudieron cargar zonas de tráfico");
  }
  return res.json();
}

export async function fetchComments(limit) {
  const url = typeof limit === "number" ? `${API_BASE}/survey-comments?limit=${limit}` : `${API_BASE}/survey-comments`;
  const res = await fetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "No se pudieron cargar comentarios");
  }
  return res.json();
}
