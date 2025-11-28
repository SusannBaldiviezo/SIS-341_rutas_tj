from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import pandas as pd

from algorithms import compute_shortest_path, prepare_graph_with_traffic
from nlp_analysis import load_survey_responses, summarize_survey_texts
from utils import (
    DATA_DIR,
    PROCESSED_DIR,
    parse_time_to_minutes,
    load_geojson_map,
    load_graph_safe,
    load_pois,
    load_traffic_data,
)


class Coordinate(BaseModel):
    lat: float
    lon: float


class RouteRequest(BaseModel):
    origin: Coordinate
    destination: Coordinate
    mode: str = Field(
        "dijkstra",
        description="dijkstra | astar",
    )
    cost: str = Field(
        "distancia",
        description="distancia | tiempo_trafico",
    )
    hour: Optional[str] = Field(None, description="HH:MM para ponderar tráfico (opcional)")


class RouteStep(BaseModel):
    lat: float
    lon: float


class RouteResponse(BaseModel):
    mode: str
    distance_m: float
    estimated_minutes: Optional[float]
    steps: List[RouteStep]


class NLPInsightsResponse(BaseModel):
    sentiment_score: float
    top_keywords: List[str]
    bigrams: List[str]


app = FastAPI(title="Rutas Tarija", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # abierto para entorno local
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Paths (adjust if you move files)
GRAPH_PATH = DATA_DIR / "tarija_centro.graphml"
TRAFFIC_PATH = DATA_DIR / "tarija_trafico.csv"
TRAFFIC_JSON_PATH = PROCESSED_DIR / "trafico_data.json"
SURVEY_PATH = DATA_DIR / "tarija_encuestas.csv"
POIS_PATH = DATA_DIR / "tarija_puntos_interes.csv"
POIS_PROCESSED_PATH = PROCESSED_DIR / "puntos_interes.json"
MAP_GEOJSON_PATH = PROCESSED_DIR / "tarija_map.geojson"

# Bounding box soportado (centro de Tarija)
SUPPORTED_BBOX = {
    "north": -21.5200,
    "south": -21.5450,
    "east": -64.7150,
    "west": -64.7450,
}


# Load resources lazily to avoid blocking startup if files are missing
graph_cache = None
traffic_cache = None
pois_cache = None


@app.on_event("startup")
async def startup_event():
    global graph_cache, traffic_cache, pois_cache
    graph_cache = load_graph_safe(GRAPH_PATH)
    pois_cache = load_pois(POIS_PATH) or []

    csv_traffic = load_traffic_data(TRAFFIC_PATH)
    json_traffic = load_traffic_data(TRAFFIC_JSON_PATH)

    if csv_traffic is not None and not csv_traffic.empty:
        traffic_cache = csv_traffic
    elif json_traffic is not None and not json_traffic.empty:
        traffic_cache = json_traffic
    elif graph_cache is not None:
        traffic_cache = build_synthetic_traffic_from_pois(graph_cache, pois_cache)
    else:
        traffic_cache = None

    # Si los IDs no matchean nada del grafo, usa sintético basado en POIs
    if graph_cache is not None and (traffic_cache is None or traffic_cache.empty or _count_matching_edges(graph_cache, traffic_cache) == 0):
        traffic_cache = build_synthetic_traffic_from_pois(graph_cache, pois_cache)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/route", response_model=RouteResponse)
def route(req: RouteRequest):
    if graph_cache is None:
        raise HTTPException(
            status_code=503,
            detail="El grafo no está listo. Genera o coloca tarija_centro.graphml en data/",
        )

    if not _point_in_bbox(req.origin) or not _point_in_bbox(req.destination):
        raise HTTPException(
            status_code=400,
            detail="Los puntos deben estar dentro del bbox soportado (centro de Tarija).",
        )

    use_time = req.cost.lower() == "tiempo_trafico"
    target_hour = req.hour if use_time else None

    graph = prepare_graph_with_traffic(graph_cache, traffic_cache, target_time=target_hour)

    mode = req.mode.lower()
    if mode not in {"dijkstra", "astar"}:
        raise HTTPException(status_code=400, detail="Modo no soportado. Usa dijkstra o astar.")

    result = compute_shortest_path(
        graph=graph,
        origin=(req.origin.lat, req.origin.lon),
        destination=(req.destination.lat, req.destination.lon),
        mode=mode,
        prefer_time=use_time,
    )

    if result is None:
        raise HTTPException(status_code=404, detail="No se encontró ruta entre los puntos")

    path_nodes, total_dist, est_minutes = result
    steps = [
        RouteStep(lat=graph.nodes[n]["y"], lon=graph.nodes[n]["x"])
        for n in path_nodes
    ]
    return RouteResponse(
        mode=req.mode,
        distance_m=total_dist,
        estimated_minutes=est_minutes,
        steps=steps,
    )


@app.get("/nlp-insights", response_model=NLPInsightsResponse)
def nlp_insights(top_k: int = 10):
    df = load_survey_responses(SURVEY_PATH)
    if df is None or df.empty:
        raise HTTPException(
            status_code=404,
            detail="No hay encuestas en data/tarija_encuestas.csv",
        )

    summary = summarize_survey_texts(df, top_k=top_k)
    return NLPInsightsResponse(**summary)


@app.get("/pois")
def pois():
    # Usa solo el CSV fuente para evitar desfaces
    data = load_pois(POIS_PATH)
    if not data:
        raise HTTPException(status_code=404, detail="No hay puntos de interés disponibles")
    return data


@app.get("/map-geojson")
def map_geojson():
    data = load_geojson_map(MAP_GEOJSON_PATH)
    if not data:
        raise HTTPException(
            status_code=404,
            detail="No hay GeoJSON. Genera data/processed/tarija_map.geojson con data_processor.py",
        )
    return data


@app.get("/traffic-zones")
def traffic_zones(hour: Optional[str] = None):
    """
    Devuelve segmentos con velocidad estimada y severidad (para pintar congestión).
    """
    if graph_cache is None:
        raise HTTPException(status_code=503, detail="El grafo no está listo.")
    if traffic_cache is None or traffic_cache.empty:
        raise HTTPException(status_code=404, detail="No hay datos de tráfico.")

    speed_lookup = _build_speed_lookup(traffic_cache, hour)
    segments = []
    for u, v, k, data in graph_cache.edges(keys=True, data=True):
        length_m = float(data.get("length", 1.0))
        speed = speed_lookup.get((u, v)) or speed_lookup.get((v, u)) or None
        if speed is None:
            continue
        severity = "baja"
        if speed < 15:
            severity = "alta"
        elif speed < 22:
            severity = "media"

        if "geometry" in data:
            coords = [[lat, lon] for lon, lat in list(data["geometry"].coords)]
        else:
            coords = [[graph_cache.nodes[u]["y"], graph_cache.nodes[u]["x"]], [graph_cache.nodes[v]["y"], graph_cache.nodes[v]["x"]]]

        segments.append(
            {
                "u": u,
                "v": v,
                "key": k,
                "speed_kmh": speed,
                "length_m": length_m,
                "severity": severity,
                "coords": coords,
            }
        )
    if not segments:
        raise HTTPException(status_code=404, detail="No hay segmentos con velocidad para la hora dada.")
    return {"segments": segments}


def _point_in_bbox(coord: Coordinate) -> bool:
    return (
        SUPPORTED_BBOX["south"] <= coord.lat <= SUPPORTED_BBOX["north"]
        and SUPPORTED_BBOX["west"] <= coord.lon <= SUPPORTED_BBOX["east"]
    )


def _build_speed_lookup(df, target_time: Optional[str]):
    """
    Construye un dict {(u,v): speed_kmh} aplicando filtro por hora si existe timestamp.
    """
    if df is None or df.empty:
        return {}

    target_minutes = parse_time_to_minutes(target_time) if target_time else None
    tmp = df.copy()

    if target_minutes is not None and "timestamp" in tmp.columns:
        tmp["_t_min"] = tmp["timestamp"].astype(str).apply(parse_time_to_minutes)
        tmp = tmp[tmp["_t_min"].notnull()]
        tmp["_diff"] = (tmp["_t_min"] - target_minutes).abs()
        tmp = tmp.sort_values(["edge_u", "edge_v", "_diff"])
        tmp = tmp.groupby(["edge_u", "edge_v"], as_index=False).first()
    elif target_minutes is not None and {"hora_inicio", "hora_fin"}.issubset(tmp.columns):
        tmp["_ini"] = tmp["hora_inicio"].apply(parse_time_to_minutes)
        tmp["_fin"] = tmp["hora_fin"].apply(parse_time_to_minutes)
        tmp = tmp[
            tmp["_ini"].notnull()
            & tmp["_fin"].notnull()
            & (target_minutes >= tmp["_ini"])
            & (target_minutes <= tmp["_fin"])
        ]

    lookup = {}
    for _, row in tmp.iterrows():
        try:
            u, v = int(row.edge_u), int(row.edge_v)
        except Exception:
            continue
        try:
            speed = float(row.avg_speed_kmh)
        except Exception:
            speed = None
        if speed is None and "congestion_level" in row:
            try:
                congestion = float(row.congestion_level)
                speed = max(25 * (1 - 0.15 * congestion), 8)
            except Exception:
                speed = None
        if speed is not None:
            lookup[(u, v)] = speed
    return lookup


def build_synthetic_traffic_from_pois(graph, pois):
    """
    Genera un DataFrame de tráfico usando cercanía a POIs.
    Penaliza velocidad cerca de hospitales/colegios/plazas en horas pico (12-14, 19-20).
    """
    if graph is None:
        return None
    if not pois:
        return None
    # Ventanas exclusivas (picos mañana/mediodía/noche)
    windows = [
        ("00:00", "08:00", "off"),
        ("08:00", "10:00", "peak"),
        ("10:00", "12:00", "off"),
        ("12:00", "14:00", "peak"),
        ("14:00", "19:00", "off"),
        ("19:00", "20:00", "peak"),
        ("20:00", "23:59", "off"),
    ]
    radius_deg = 0.0022  # ~250 m
    base_speed = 35.0
    rows = []
    for u, v, k, data in graph.edges(keys=True, data=True):
        ux, uy = graph.nodes[u]["x"], graph.nodes[u]["y"]
        vx, vy = graph.nodes[v]["x"], graph.nodes[v]["y"]
        cx, cy = (ux + vx) / 2, (uy + vy) / 2
        speed_peak = base_speed
        speed_off = base_speed

        for p in pois:
            try:
                plat = float(p.get("lat") or p.get("latitude") or p.get("latitud"))
                plon = float(p.get("lon") or p.get("lng") or p.get("longitude") or p.get("longitud"))
            except Exception:
                continue
            dx = cx - plon
            dy = cy - plat
            if dx * dx + dy * dy > (radius_deg ** 2):
                continue
            cat = f"{p.get('categoria','')}".lower()
            name = f"{p.get('nombre','')}".lower()
            is_hospital = "hospital" in cat or "hospital" in name
            is_school = "colegio" in cat or "escuela" in cat or "colegio" in name or "escuela" in name
            is_plaza = "plaza" in cat or "parque" in cat or "plaza" in name or "parque" in name

            if is_hospital:
                speed_peak = min(speed_peak, 8.0)
                speed_off = min(speed_off, 26.0)
            if is_school:
                speed_peak = min(speed_peak, 6.0)
                speed_off = min(speed_off, 24.0)
            if is_plaza:
                speed_peak = min(speed_peak, 12.0)
                speed_off = min(speed_off, 28.0)

        # Genera filas exclusivas por ventana
        for ini, fin, wtype in windows:
            rows.append(
                {
                    "edge_u": u,
                    "edge_v": v,
                    "avg_speed_kmh": speed_peak if wtype == "peak" else speed_off,
                    "hora_inicio": ini,
                    "hora_fin": fin,
                }
            )

    return pd.DataFrame(rows)


def _count_matching_edges(graph, traffic_df):
    """
    Cuenta cuántas filas del tráfico coinciden con aristas del grafo.
    """
    if traffic_df is None or traffic_df.empty:
        return 0
    count = 0
    edges = set((int(u), int(v)) for u, v in zip(traffic_df.edge_u, traffic_df.edge_v))
    for u, v in graph.edges():
        if (u, v) in edges or (v, u) in edges:
            count += 1
    return count
